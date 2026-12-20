package mr

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"math/rand"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

// Faults are ways a worker can be made to misbehave, for testing the coordinator.
type Faults struct {
	CrashProbability float64       // at each checkpoint inside a task, exit without a word with this probability
	StallProbability float64       // at the start of a task, sleep for Stall with this probability
	Stall            time.Duration // how long a stalled task sleeps
	Slow             time.Duration // sleep this long in every task: a machine that is slow all the time
	Random           *rand.Rand
}

// Worker asks a coordinator for tasks and carries them out until told to exit.
type Worker struct {
	Name        string
	Coordinator string // base URL
	Faults      Faults
	client      http.Client
}

func (w *Worker) post(path string, in, out any) error {
	body, _ := json.Marshal(in)
	response, err := w.client.Post(w.Coordinator+path, "application/json", bytes.NewReader(body))
	if err != nil {
		return err
	}
	defer response.Body.Close()
	if out == nil {
		io.Copy(io.Discard, response.Body)
		return nil
	}
	return json.NewDecoder(response.Body).Decode(out)
}

// checkpoint is a place where a real machine could die. With crash injection on, sometimes this one does:
// no report, no cleanup, exactly like a power cut.
func (w *Worker) checkpoint() {
	if w.Faults.CrashProbability > 0 && w.Faults.Random.Float64() < w.Faults.CrashProbability {
		os.Exit(137)
	}
}

// run executes a user command with `input` on standard input and returns what it wrote.
func run(argv []string, job *Job, kind string, id int, input io.Reader) ([]byte, time.Duration, error) {
	cmd := exec.Command(argv[0], argv[1:]...)
	cmd.Env = append(os.Environ(), fmt.Sprintf("MR_TASK_KIND=%s", kind), fmt.Sprintf("MR_TASK_ID=%d", id), fmt.Sprintf("MR_REDUCERS=%d", job.Reducers))
	for k, v := range job.Env {
		cmd.Env = append(cmd.Env, k+"="+v)
	}
	cmd.Stdin = input
	var stdout, stderr bytes.Buffer
	cmd.Stdout, cmd.Stderr = &stdout, &stderr
	start := time.Now()
	err := cmd.Run()
	if err != nil {
		message := strings.TrimSpace(stderr.String())
		if len(message) > 300 {
			message = message[len(message)-300:]
		}
		return nil, time.Since(start), fmt.Errorf("%s: %v: %s", argv[0], err, message)
	}
	return stdout.Bytes(), time.Since(start), nil
}

func parseLines(data []byte) []Record {
	var out []Record
	for _, line := range strings.Split(string(data), "\n") {
		if line != "" {
			out = append(out, ParseRecord(line))
		}
	}
	return out
}

func (w *Worker) doMap(t Task) (string, Stats, error) {
	var stats Stats
	job := t.Job
	input, err := os.ReadFile(t.Input)
	if err != nil {
		return "", stats, err
	}
	stats.RecordsIn = int64(bytes.Count(input, []byte{'\n'}))
	if len(input) > 0 && input[len(input)-1] != '\n' {
		stats.RecordsIn++
	}
	output, took, err := run(job.Map, job, "map", t.ID, bytes.NewReader(input))
	stats.AppMillis += took.Milliseconds()
	if err != nil {
		return "", stats, err
	}
	w.checkpoint()
	parts := make([][]Record, job.Reducers)
	for _, r := range parseLines(output) {
		p := job.Partition(r.Key)
		parts[p] = append(parts[p], r)
		stats.MapEmitted++
	}
	// Everything goes into a temporary directory that is renamed when complete. A reader never sees half
	// of a map task's output, and a crash leaves nothing that looks finished.
	base := filepath.Join(job.WorkDir, w.Name)
	final := filepath.Join(base, fmt.Sprintf("map-%d-%d", t.ID, t.Attempt))
	temp := filepath.Join(base, fmt.Sprintf(".tmp-map-%d-%d", t.ID, t.Attempt))
	if err := os.MkdirAll(temp, 0o755); err != nil {
		return "", stats, err
	}
	for p, records := range parts {
		SortRecords(records)
		if len(job.Combine) > 0 && len(records) > 0 {
			var sorted bytes.Buffer
			WriteRecords(&sorted, records)
			combined, took, err := run(job.Combine, job, "combine", t.ID, &sorted)
			stats.AppMillis += took.Milliseconds()
			if err != nil {
				return "", stats, err
			}
			records = parseLines(combined)
			SortRecords(records)
		}
		file, err := os.Create(filepath.Join(temp, fmt.Sprintf("part-%d", p)))
		if err != nil {
			return "", stats, err
		}
		n, err := WriteRecords(file, records)
		file.Close()
		if err != nil {
			return "", stats, err
		}
		stats.RecordsOut += int64(len(records))
		stats.BytesOut += n
		if p == job.Reducers/2 {
			w.checkpoint()
		}
	}
	w.checkpoint()
	if err := os.Rename(temp, final); err != nil {
		return "", stats, err
	}
	return final, stats, nil
}

func (w *Worker) doReduce(t Task) (Stats, error) {
	var stats Stats
	job := t.Job
	var paths []string
	for _, dir := range t.MapDirs {
		paths = append(paths, filepath.Join(dir, fmt.Sprintf("part-%d", t.ID)))
	}
	// The merged, sorted input streams into the reduce command through a pipe.
	reader, writer := io.Pipe()
	merged := make(chan error, 1)
	go func() {
		buffered := bufferedWriter(writer)
		count, err := Merge(paths, func(r Record) error {
			_, err := fmt.Fprintf(buffered, "%s\t%s\n", r.Key, r.Value)
			return err
		})
		stats.RecordsIn = count
		if err == nil {
			err = buffered.Flush()
		}
		writer.CloseWithError(err)
		merged <- err
	}()
	output, took, err := run(job.Reduce, job, "reduce", t.ID, reader)
	reader.Close()
	stats.AppMillis = took.Milliseconds()
	if mergeErr := <-merged; mergeErr != nil && !strings.Contains(mergeErr.Error(), "closed pipe") {
		return stats, mergeErr // usually: a map output file is gone because its worker was lost
	}
	if err != nil {
		return stats, err
	}
	w.checkpoint()
	if err := os.MkdirAll(job.OutDir, 0o755); err != nil {
		return stats, err
	}
	final := filepath.Join(job.OutDir, fmt.Sprintf("part-%05d", t.ID))
	temp := fmt.Sprintf("%s.tmp-%s-%d", final, w.Name, t.Attempt)
	if err := os.WriteFile(temp, output, 0o644); err != nil {
		return stats, err
	}
	w.checkpoint()
	// Two copies of the same reduce task write the same bytes, so whichever rename comes last changes nothing.
	if err := os.Rename(temp, final); err != nil {
		return stats, err
	}
	stats.BytesOut = int64(len(output))
	stats.RecordsOut = int64(bytes.Count(output, []byte{'\n'}))
	return stats, nil
}

// Run works until the coordinator says exit or stops answering.
func (w *Worker) Run() {
	if w.Faults.Random == nil {
		w.Faults.Random = rand.New(rand.NewSource(time.Now().UnixNano()))
	}
	w.client.Timeout = 10 * time.Second
	stop := make(chan struct{})
	defer close(stop)
	go func() {
		// Heartbeats, so that a long task is not mistaken for a dead worker.
		ticker := time.NewTicker(100 * time.Millisecond)
		defer ticker.Stop()
		for {
			select {
			case <-stop:
				return
			case <-ticker.C:
				w.post("/ping", map[string]string{"worker": w.Name}, nil)
			}
		}
	}()
	for {
		var t Task
		if err := w.post("/task", map[string]string{"worker": w.Name}, &t); err != nil {
			return // the coordinator is gone: the job is over
		}
		switch t.Kind {
		case "exit":
			return
		case "wait":
			time.Sleep(20 * time.Millisecond)
			continue
		}
		start := time.Now()
		if w.Faults.Slow > 0 {
			time.Sleep(w.Faults.Slow)
		}
		if w.Faults.StallProbability > 0 && w.Faults.Random.Float64() < w.Faults.StallProbability {
			time.Sleep(w.Faults.Stall)
		}
		w.checkpoint()
		report := Report{Worker: w.Name, Kind: t.Kind, ID: t.ID, Attempt: t.Attempt}
		var err error
		if t.Kind == "map" {
			report.Dir, report.Stats, err = w.doMap(t)
		} else {
			report.Stats, err = w.doReduce(t)
		}
		report.OK = err == nil
		if err != nil {
			report.Error = err.Error()
		}
		report.Stats.TotalMillis = time.Since(start).Milliseconds()
		w.checkpoint()
		if w.post("/done", report, nil) != nil {
			return
		}
	}
}
