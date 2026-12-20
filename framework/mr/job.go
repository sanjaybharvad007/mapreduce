// Package mr is a MapReduce framework in the shape of Dean and Ghemawat's paper (OSDI 2004): a
// coordinator hands map and reduce tasks to workers, re-executes what failed workers were doing, and
// may run backup copies of slow tasks. docs/design.md describes it; docs/protocol.md the messages.
package mr

import (
	"encoding/json"
	"fmt"
	"os"
)

// Job is everything the coordinator needs to run one computation.
//
// Map and Reduce are commands, not functions: a map command reads one input split on standard input and
// writes "key<TAB>value" lines; a reduce command reads such lines sorted by key (all lines of a key
// together) and writes its output lines. Any language can be used for them.
type Job struct {
	Name    string   `json:"name"`
	Inputs  []string `json:"inputs"` // one map task per file
	Map     []string `json:"map"`
	Reduce  []string `json:"reduce"`
	Combine []string `json:"combine,omitempty"` // optional: reduces a map task's output before it is stored

	Reducers    int      `json:"reducers"`
	Partitioner string   `json:"partitioner"`            // "hash" (default) or "range"
	SplitPoints []string `json:"split_points,omitempty"` // range: Reducers-1 keys in ascending order

	WorkDir string `json:"work_dir"` // intermediate files, one directory per worker
	OutDir  string `json:"out_dir"`  // part-00000 ... part-(Reducers-1)

	WorkerTimeoutMs   int     `json:"worker_timeout_ms"`   // a worker silent for this long is taken for dead
	TaskTimeoutMs     int     `json:"task_timeout_ms"`     // an attempt running this long is given up
	Backup            bool    `json:"backup"`              // run a second copy of tasks that lag behind
	BackupAfterFactor float64 `json:"backup_after_factor"` // "lagging" = this many times the median task time
	LocalDisk         bool    `json:"local_disk"`          // a dead worker's finished map output is lost with it
	MaxFailures       int     `json:"max_failures"`        // a task whose command fails this often fails the job (default 4)

	Env map[string]string `json:"env,omitempty"` // extra environment for the map, combine and reduce commands
}

// LoadJob reads a job file and fills in defaults.
func LoadJob(path string) (*Job, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var j Job
	if err := json.Unmarshal(data, &j); err != nil {
		return nil, fmt.Errorf("%s: %v", path, err)
	}
	return &j, j.Validate()
}

func (j *Job) Validate() error {
	if j.Partitioner == "" {
		j.Partitioner = "hash"
	}
	if j.WorkerTimeoutMs == 0 {
		j.WorkerTimeoutMs = 2000
	}
	if j.TaskTimeoutMs == 0 {
		j.TaskTimeoutMs = 60000
	}
	if j.MaxFailures == 0 {
		j.MaxFailures = 4
	}
	if j.BackupAfterFactor == 0 {
		j.BackupAfterFactor = 2
	}
	switch {
	case len(j.Inputs) == 0:
		return fmt.Errorf("a job needs at least one input")
	case len(j.Map) == 0 || len(j.Reduce) == 0:
		return fmt.Errorf("a job needs a map and a reduce command")
	case j.Reducers < 1:
		return fmt.Errorf("a job needs at least one reducer")
	case j.WorkDir == "" || j.OutDir == "":
		return fmt.Errorf("a job needs work_dir and out_dir")
	case j.Partitioner != "hash" && j.Partitioner != "range":
		return fmt.Errorf("the partitioner is hash or range")
	case j.Partitioner == "range" && len(j.SplitPoints) != j.Reducers-1:
		return fmt.Errorf("a range partitioner for %d reducers needs %d split points", j.Reducers, j.Reducers-1)
	}
	for i := 1; i < len(j.SplitPoints); i++ {
		if j.SplitPoints[i-1] > j.SplitPoints[i] {
			return fmt.Errorf("split points must ascend")
		}
	}
	return nil
}

// Task is what a worker is told to do.
type Task struct {
	Kind    string `json:"kind"` // "map", "reduce", "wait" or "exit"
	ID      int    `json:"id"`
	Attempt int    `json:"attempt"`
	Backup  bool   `json:"backup,omitempty"`
	Input   string `json:"input,omitempty"` // map: the split to read
	// reduce: for every map task, the directory holding its output; the worker reads part-<ID> in each.
	MapDirs []string `json:"map_dirs,omitempty"`
	Job     *Job     `json:"job,omitempty"`
}

// Stats is what a worker reports about a finished attempt.
type Stats struct {
	RecordsIn   int64 `json:"records_in"`   // map: input lines; reduce: merged records
	RecordsOut  int64 `json:"records_out"`  // map: records stored (after the combiner); reduce: output lines
	MapEmitted  int64 `json:"map_emitted"`  // map: records the map command wrote, before the combiner
	BytesOut    int64 `json:"bytes_out"`    // map: intermediate bytes stored; reduce: output bytes
	AppMillis   int64 `json:"app_millis"`   // time inside the user's commands
	TotalMillis int64 `json:"total_millis"` // the whole attempt, as the worker measured it
}

// Report is a worker's message that an attempt ended.
type Report struct {
	Worker  string `json:"worker"`
	Kind    string `json:"kind"`
	ID      int    `json:"id"`
	Attempt int    `json:"attempt"`
	OK      bool   `json:"ok"`
	Error   string `json:"error,omitempty"`
	Dir     string `json:"dir,omitempty"` // map: where the output was stored
	Stats   Stats  `json:"stats"`
}

// Event is one line of the coordinator's log.
type Event struct {
	Millis  int64  `json:"ms"` // since the job started
	Event   string `json:"event"`
	Kind    string `json:"kind,omitempty"`
	ID      int    `json:"id"`
	Attempt int    `json:"attempt"`
	Worker  string `json:"worker,omitempty"`
	Backup  bool   `json:"backup,omitempty"`
	Detail  string `json:"detail,omitempty"`
	Stats   *Stats `json:"stats,omitempty"`
}
