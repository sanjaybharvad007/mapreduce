package mr

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"
)

type taskState int

const (
	idle taskState = iota
	running
	done
)

type attempt struct {
	number  int
	worker  string
	started time.Time
	backup  bool
}

type task struct {
	kind     string
	id       int
	state    taskState
	attempts []attempt // running attempts
	next     int       // number for the next attempt
	dir      string    // map: where the winning attempt stored its output
	winner   string    // the worker whose attempt was accepted
	millis   int64     // duration of the accepted attempt
	failures int       // attempts whose command failed (not: whose worker died)
}

type workerInfo struct {
	lastSeen time.Time
	dead     bool
}

// Coordinator schedules one job.
type Coordinator struct {
	mu      sync.Mutex
	job     *Job
	maps    []*task
	reduces []*task
	workers map[string]*workerInfo
	started time.Time
	events  []Event
	log     io.Writer
	done    chan struct{}
	closed  bool
	failure string // why the job was given up, if it was
	now     func() time.Time // replaced in tests
}

func NewCoordinator(job *Job, log io.Writer) *Coordinator {
	c := &Coordinator{job: job, workers: map[string]*workerInfo{}, log: log, done: make(chan struct{}), now: time.Now}
	c.started = c.now()
	for i := range job.Inputs {
		c.maps = append(c.maps, &task{kind: "map", id: i})
	}
	for i := 0; i < job.Reducers; i++ {
		c.reduces = append(c.reduces, &task{kind: "reduce", id: i})
	}
	return c
}

// Done is closed when every reduce task has finished.
func (c *Coordinator) Done() <-chan struct{} { return c.done }

func (c *Coordinator) record(e Event) {
	e.Millis = c.now().Sub(c.started).Milliseconds()
	c.events = append(c.events, e)
	if c.log != nil {
		line, _ := json.Marshal(e)
		c.log.Write(append(line, '\n'))
	}
}

func allDone(tasks []*task) bool {
	for _, t := range tasks {
		if t.state != done {
			return false
		}
	}
	return true
}

func (c *Coordinator) touch(worker string) {
	w := c.workers[worker]
	if w == nil {
		w = &workerInfo{}
		c.workers[worker] = w
		c.record(Event{Event: "worker-joined", Worker: worker})
	}
	w.lastSeen = c.now()
}

// median duration of the finished tasks of one kind, in milliseconds; 0 if fewer than three finished.
func medianMillis(tasks []*task) int64 {
	var d []int64
	for _, t := range tasks {
		if t.state == done {
			d = append(d, t.millis)
		}
	}
	if len(d) < 3 {
		return 0
	}
	sort.Slice(d, func(i, j int) bool { return d[i] < d[j] })
	return d[len(d)/2]
}

func (c *Coordinator) assign(t *task, worker string, backup bool) Task {
	a := attempt{number: t.next, worker: worker, started: c.now(), backup: backup}
	t.next++
	t.attempts = append(t.attempts, a)
	t.state = running
	c.record(Event{Event: "assign", Kind: t.kind, ID: t.id, Attempt: a.number, Worker: worker, Backup: backup})
	out := Task{Kind: t.kind, ID: t.id, Attempt: a.number, Backup: backup, Job: c.job}
	if t.kind == "map" {
		out.Input = c.job.Inputs[t.id]
	} else {
		for _, m := range c.maps {
			out.MapDirs = append(out.MapDirs, m.dir)
		}
	}
	return out
}

// NextTask answers a worker that asks for work.
func (c *Coordinator) NextTask(worker string) Task {
	c.mu.Lock()
	defer c.mu.Unlock()
	if w := c.workers[worker]; w != nil && w.dead {
		// A worker that was given up on and turns out to be alive: its files are gone, so it must not go on.
		return Task{Kind: "exit"}
	}
	c.touch(worker)
	if c.closed {
		return Task{Kind: "exit"}
	}
	// Reduce tasks wait until every map task is done: they need all of the map output.
	phase := c.maps
	if allDone(c.maps) {
		phase = c.reduces
	}
	for _, t := range phase {
		if t.state == idle {
			return c.assign(t, worker, false)
		}
	}
	if c.job.Backup {
		// Nothing left to start. Give this worker a second copy of the task that has been running longest,
		// if it has run clearly longer than its finished siblings took.
		if median := medianMillis(phase); median > 0 {
			var slowest *task
			for _, t := range phase {
				if t.state != running || len(t.attempts) != 1 || t.attempts[0].worker == worker {
					continue
				}
				if slowest == nil || t.attempts[0].started.Before(slowest.attempts[0].started) {
					slowest = t
				}
			}
			if slowest != nil && float64(c.now().Sub(slowest.attempts[0].started).Milliseconds()) > c.job.BackupAfterFactor*float64(median) {
				return c.assign(slowest, worker, true)
			}
		}
	}
	return Task{Kind: "wait"}
}

func (t *task) dropAttempt(number int) (attempt, bool) {
	for i, a := range t.attempts {
		if a.number == number {
			t.attempts = append(t.attempts[:i], t.attempts[i+1:]...)
			return a, true
		}
	}
	return attempt{}, false
}

// Finish takes a worker's report about an attempt.
func (c *Coordinator) Finish(r Report) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if w := c.workers[r.Worker]; w == nil || w.dead {
		return // from a worker that was given up on: its output directory has been removed
	}
	c.touch(r.Worker)
	tasks := c.maps
	if r.Kind == "reduce" {
		tasks = c.reduces
	}
	if r.ID < 0 || r.ID >= len(tasks) {
		return
	}
	t := tasks[r.ID]
	a, known := t.dropAttempt(r.Attempt)
	if !known {
		return // an attempt that was already given up
	}
	stats := r.Stats
	if !r.OK {
		c.record(Event{Event: "failed", Kind: t.kind, ID: t.id, Attempt: r.Attempt, Worker: r.Worker, Detail: r.Error})
		// A reduce task that could not read a map output file is not at fault: the file went with its worker.
		if !(t.kind == "reduce" && isMissingInput(r.Error)) {
			t.failures++
		}
		if t.failures >= c.job.MaxFailures && !c.closed {
			// The same command failing again and again on the same input is a bug in it, not bad luck.
			c.closed = true
			c.failure = fmt.Sprintf("%s task %d failed %d times: %s", t.kind, t.id, t.failures, r.Error)
			c.record(Event{Event: "job-failed", Kind: t.kind, ID: t.id, Detail: r.Error})
			close(c.done)
			return
		}
		if t.state == running && len(t.attempts) == 0 {
			t.state = idle
		}
		return
	}
	if t.state == done {
		// Another attempt of the same task got there first. This one's output is identical and unused.
		c.record(Event{Event: "late", Kind: t.kind, ID: t.id, Attempt: r.Attempt, Worker: r.Worker, Backup: a.backup, Stats: &stats})
		return
	}
	t.state, t.dir, t.winner = done, r.Dir, r.Worker
	t.millis = c.now().Sub(a.started).Milliseconds()
	t.attempts = nil // any other copy still running is no longer needed
	c.record(Event{Event: "done", Kind: t.kind, ID: t.id, Attempt: r.Attempt, Worker: r.Worker, Backup: a.backup, Stats: &stats})
	if allDone(c.reduces) && !c.closed {
		c.closed = true
		c.record(Event{Event: "job-done"})
		close(c.done)
	}
}

func isMissingInput(message string) bool {
	return strings.Contains(message, "no such file or directory")
}

// Failure says why the job was given up; empty if it was not.
func (c *Coordinator) Failure() string {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.failure
}

// Ping records that a worker is alive.
func (c *Coordinator) Ping(worker string) {
	c.mu.Lock()
	defer c.mu.Unlock()
	if w := c.workers[worker]; w != nil && !w.dead {
		w.lastSeen = c.now()
	}
}

// Check gives up on silent workers and on attempts that have run too long. Call it periodically.
func (c *Coordinator) Check() {
	c.mu.Lock()
	defer c.mu.Unlock()
	if c.closed {
		return
	}
	now := c.now()
	for name, w := range c.workers {
		if w.dead || now.Sub(w.lastSeen) < time.Duration(c.job.WorkerTimeoutMs)*time.Millisecond {
			continue
		}
		w.dead = true
		c.record(Event{Event: "worker-lost", Worker: name})
		for _, t := range append(append([]*task{}, c.maps...), c.reduces...) {
			for _, a := range append([]attempt{}, t.attempts...) {
				if a.worker == name {
					t.dropAttempt(a.number)
					c.record(Event{Event: "abandoned", Kind: t.kind, ID: t.id, Attempt: a.number, Worker: name, Detail: "worker lost"})
				}
			}
			if t.state == running && len(t.attempts) == 0 {
				t.state = idle
			}
		}
		if c.job.LocalDisk {
			// The worker's disk went with it: map output it had finished has to be produced again.
			for _, t := range c.maps {
				if t.state == done && t.winner == name {
					t.state, t.dir, t.winner = idle, "", ""
					c.record(Event{Event: "output-lost", Kind: "map", ID: t.id, Worker: name})
				}
			}
			os.RemoveAll(filepath.Join(c.job.WorkDir, name))
		}
	}
	limit := time.Duration(c.job.TaskTimeoutMs) * time.Millisecond
	for _, t := range append(append([]*task{}, c.maps...), c.reduces...) {
		for _, a := range append([]attempt{}, t.attempts...) {
			if now.Sub(a.started) > limit {
				t.dropAttempt(a.number)
				c.record(Event{Event: "abandoned", Kind: t.kind, ID: t.id, Attempt: a.number, Worker: a.worker, Detail: "task timeout"})
			}
		}
		if t.state == running && len(t.attempts) == 0 {
			t.state = idle
		}
	}
}

// Summary describes a finished (or unfinished) job in numbers.
type Summary struct {
	Name          string `json:"name"`
	Done          bool   `json:"done"`
	Failure       string `json:"failure,omitempty"`
	Millis        int64  `json:"millis"`
	MapTasks      int    `json:"map_tasks"`
	ReduceTasks   int    `json:"reduce_tasks"`
	Attempts      int    `json:"attempts"`
	Failed        int    `json:"failed"`
	Abandoned     int    `json:"abandoned"`
	Backups       int    `json:"backups"`
	BackupsWon    int    `json:"backups_won"`
	OutputsLost   int    `json:"map_outputs_lost"`
	WorkersSeen   int    `json:"workers_seen"`
	WorkersLost   int    `json:"workers_lost"`
	MapEmitted    int64  `json:"map_records_emitted"`
	ShuffleRecs   int64  `json:"shuffle_records"`
	ShuffleBytes  int64  `json:"shuffle_bytes"`
	OutputRecords int64  `json:"output_records"`
	OutputBytes   int64  `json:"output_bytes"`
}

func (c *Coordinator) Summary() Summary {
	c.mu.Lock()
	defer c.mu.Unlock()
	s := Summary{Name: c.job.Name, Done: c.closed && c.failure == "", Failure: c.failure, MapTasks: len(c.maps), ReduceTasks: len(c.reduces), WorkersSeen: len(c.workers)}
	// Shuffle and output figures count the attempt that was accepted last for each task: a map task that
	// ran again after its output was lost is counted once.
	accepted := map[string]*Stats{}
	for _, e := range c.events {
		switch e.Event {
		case "assign":
			s.Attempts++
			if e.Backup {
				s.Backups++
			}
		case "failed":
			s.Failed++
		case "abandoned":
			s.Abandoned++
		case "output-lost":
			s.OutputsLost++
		case "worker-lost":
			s.WorkersLost++
		case "done":
			if e.Backup {
				s.BackupsWon++
			}
			accepted[fmt.Sprintf("%s/%d", e.Kind, e.ID)] = e.Stats
		case "job-done":
			s.Millis = e.Millis
		}
	}
	for key, st := range accepted {
		if key[0] == 'm' {
			s.MapEmitted += st.MapEmitted
			s.ShuffleRecs += st.RecordsOut
			s.ShuffleBytes += st.BytesOut
		} else {
			s.OutputRecords += st.RecordsOut
			s.OutputBytes += st.BytesOut
		}
	}
	return s
}

// Handler serves the three messages of docs/protocol.md.
func (c *Coordinator) Handler() http.Handler {
	mux := http.NewServeMux()
	decode := func(w http.ResponseWriter, r *http.Request, into any) bool {
		if err := json.NewDecoder(io.LimitReader(r.Body, 1<<20)).Decode(into); err != nil {
			http.Error(w, err.Error(), http.StatusBadRequest)
			return false
		}
		return true
	}
	mux.HandleFunc("POST /task", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Worker string `json:"worker"`
		}
		if !decode(w, r, &in) || in.Worker == "" {
			return
		}
		json.NewEncoder(w).Encode(c.NextTask(in.Worker))
	})
	mux.HandleFunc("POST /done", func(w http.ResponseWriter, r *http.Request) {
		var in Report
		if decode(w, r, &in) {
			c.Finish(in)
			w.Write([]byte("{}\n"))
		}
	})
	mux.HandleFunc("POST /ping", func(w http.ResponseWriter, r *http.Request) {
		var in struct {
			Worker string `json:"worker"`
		}
		if decode(w, r, &in) {
			c.Ping(in.Worker)
			w.Write([]byte("{}\n"))
		}
	})
	mux.HandleFunc("GET /status", func(w http.ResponseWriter, r *http.Request) { json.NewEncoder(w).Encode(c.Summary()) })
	return mux
}
