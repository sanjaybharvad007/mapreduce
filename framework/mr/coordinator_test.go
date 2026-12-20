package mr

import (
	"testing"
	"time"
)

// A coordinator with a clock the test moves by hand.
func newTest(t *testing.T, inputs, reducers int, change func(*Job)) (*Coordinator, *time.Time) {
	t.Helper()
	job := &Job{Name: "test", Map: []string{"cat"}, Reduce: []string{"cat"}, Reducers: reducers, WorkDir: t.TempDir(), OutDir: t.TempDir()}
	for i := 0; i < inputs; i++ {
		job.Inputs = append(job.Inputs, "in")
	}
	if change != nil {
		change(job)
	}
	if err := job.Validate(); err != nil {
		t.Fatal(err)
	}
	now := time.Unix(1000, 0)
	c := NewCoordinator(job, nil)
	c.now = func() time.Time { return now }
	c.started = now
	return c, &now
}

func finish(c *Coordinator, worker string, task Task) {
	c.Finish(Report{Worker: worker, Kind: task.Kind, ID: task.ID, Attempt: task.Attempt, OK: true, Dir: "dir-" + worker})
}

func TestMapsThenReduces(t *testing.T) {
	c, _ := newTest(t, 2, 2, nil)
	a, b := c.NextTask("w1"), c.NextTask("w2")
	if a.Kind != "map" || b.Kind != "map" || a.ID == b.ID {
		t.Fatalf("expected two different map tasks, got %+v %+v", a, b)
	}
	if c.NextTask("w3").Kind != "wait" {
		t.Fatal("reduce tasks must wait for every map task")
	}
	finish(c, "w1", a)
	if c.NextTask("w1").Kind != "wait" {
		t.Fatal("one map task is still running")
	}
	finish(c, "w2", b)
	r := c.NextTask("w1")
	if r.Kind != "reduce" || len(r.MapDirs) != 2 || r.MapDirs[0] != "dir-w1" || r.MapDirs[1] != "dir-w2" {
		t.Fatalf("expected a reduce task with both map directories, got %+v", r)
	}
	finish(c, "w1", r)
	finish(c, "w2", c.NextTask("w2"))
	select {
	case <-c.Done():
	default:
		t.Fatal("the job should be done")
	}
	if c.NextTask("w1").Kind != "exit" {
		t.Fatal("after the job, workers are told to exit")
	}
	if s := c.Summary(); !s.Done || s.Attempts != 4 {
		t.Fatalf("summary: %+v", s)
	}
}

func TestSilentWorkerIsGivenUp(t *testing.T) {
	c, now := newTest(t, 1, 1, func(j *Job) { j.WorkerTimeoutMs = 500 })
	first := c.NextTask("w1")
	*now = now.Add(400 * time.Millisecond)
	c.Check()
	if c.NextTask("w2").Kind != "wait" {
		t.Fatal("w1 is not late yet")
	}
	*now = now.Add(200 * time.Millisecond)
	c.Ping("w2")
	c.Check()
	again := c.NextTask("w2")
	if again.Kind != "map" || again.Attempt != first.Attempt+1 {
		t.Fatalf("the task should be handed out again, got %+v", again)
	}
	// The lost worker comes back with its result: too late, and it is told to stop.
	finish(c, "w1", first)
	if c.maps[0].state == done {
		t.Fatal("a report from a worker that was given up must be ignored")
	}
	if c.NextTask("w1").Kind != "exit" {
		t.Fatal("a worker that was given up must be told to exit")
	}
}

func TestHeartbeatKeepsALongTaskAlive(t *testing.T) {
	c, now := newTest(t, 1, 1, func(j *Job) { j.WorkerTimeoutMs = 500 })
	task := c.NextTask("w1")
	for i := 0; i < 10; i++ {
		*now = now.Add(300 * time.Millisecond)
		c.Ping("w1")
		c.Check()
	}
	finish(c, "w1", task)
	if c.maps[0].state != done {
		t.Fatal("a worker that sends heartbeats is alive, however long its task takes")
	}
}

func TestLostWorkerLosesItsMapOutput(t *testing.T) {
	for _, local := range []bool{true, false} {
		c, now := newTest(t, 2, 1, func(j *Job) { j.WorkerTimeoutMs = 500; j.LocalDisk = local })
		a, b := c.NextTask("w1"), c.NextTask("w2")
		finish(c, "w1", a)
		finish(c, "w2", b)
		*now = now.Add(time.Second)
		c.Ping("w2")
		c.Check() // w1 is gone
		next := c.NextTask("w2")
		if local && (next.Kind != "map" || next.ID != a.ID) {
			t.Fatalf("with local disks, w1's finished map task must run again; got %+v", next)
		}
		if !local && next.Kind != "reduce" {
			t.Fatalf("with shared storage, finished map output survives its worker; got %+v", next)
		}
	}
}

func TestBackupTask(t *testing.T) {
	c, now := newTest(t, 4, 1, func(j *Job) { j.Backup = true; j.BackupAfterFactor = 2 })
	slow := c.NextTask("slow")
	for i := 0; i < 3; i++ {
		task := c.NextTask("fast")
		*now = now.Add(100 * time.Millisecond)
		finish(c, "fast", task)
		c.Ping("slow")
	}
	// Three tasks took 100 ms each; the fourth has been running for 300 ms: longer than twice the median.
	backup := c.NextTask("fast")
	if backup.Kind != "map" || backup.ID != slow.ID || !backup.Backup {
		t.Fatalf("expected a backup copy of task %d, got %+v", slow.ID, backup)
	}
	if c.NextTask("third").Kind != "wait" {
		t.Fatal("a task gets at most one backup copy")
	}
	finish(c, "fast", backup)
	if c.maps[slow.ID].winner != "fast" {
		t.Fatal("the first copy to finish wins")
	}
	finish(c, "slow", slow) // the original arrives second
	s := c.Summary()
	if s.Backups != 1 || s.BackupsWon != 1 {
		t.Fatalf("summary: %+v", s)
	}
	if c.maps[slow.ID].dir != "dir-fast" {
		t.Fatal("a late copy must not replace the accepted output")
	}
}

func TestNoBackupForTheSameWorkerOrTooEarly(t *testing.T) {
	c, now := newTest(t, 4, 1, func(j *Job) { j.Backup = true })
	c.NextTask("slow")
	for i := 0; i < 3; i++ {
		task := c.NextTask("fast")
		*now = now.Add(100 * time.Millisecond)
		finish(c, "fast", task)
	}
	if c.NextTask("slow").Kind != "wait" {
		t.Fatal("a worker is not given a backup of its own task")
	}
	c2, now2 := newTest(t, 4, 1, func(j *Job) { j.Backup = true })
	for i := 0; i < 3; i++ {
		task := c2.NextTask("fast")
		*now2 = now2.Add(100 * time.Millisecond)
		finish(c2, "fast", task)
	}
	c2.NextTask("slow")
	*now2 = now2.Add(150 * time.Millisecond)
	if c2.NextTask("fast").Kind != "wait" {
		t.Fatal("150 ms is not yet twice the median of 100 ms")
	}
}

func TestRepeatedFailureFailsTheJob(t *testing.T) {
	c, _ := newTest(t, 1, 1, func(j *Job) { j.MaxFailures = 3 })
	for i := 0; i < 3; i++ {
		task := c.NextTask("w1")
		if task.Kind != "map" {
			t.Fatalf("attempt %d: got %+v", i, task)
		}
		c.Finish(Report{Worker: "w1", Kind: "map", ID: task.ID, Attempt: task.Attempt, OK: false, Error: "exit status 1"})
	}
	if c.Failure() == "" || c.Summary().Done {
		t.Fatal("three failures of the same task should fail the job")
	}
}

func TestMissingMapOutputIsNotTheReduceTasksFault(t *testing.T) {
	c, _ := newTest(t, 1, 1, func(j *Job) { j.MaxFailures = 2 })
	finish(c, "w1", c.NextTask("w1"))
	for i := 0; i < 5; i++ {
		task := c.NextTask("w1")
		c.Finish(Report{Worker: "w1", Kind: "reduce", ID: task.ID, Attempt: task.Attempt, OK: false, Error: "open x/part-0: no such file or directory"})
	}
	if c.Failure() != "" {
		t.Fatal("a missing input file must not count against the reduce task")
	}
}

func TestTaskTimeout(t *testing.T) {
	c, now := newTest(t, 1, 1, func(j *Job) { j.TaskTimeoutMs = 1000; j.WorkerTimeoutMs = 1 << 30 })
	c.NextTask("w1")
	*now = now.Add(2 * time.Second)
	c.Check()
	if again := c.NextTask("w2"); again.Kind != "map" || again.Attempt != 1 {
		t.Fatalf("a task that runs too long is handed out again, got %+v", again)
	}
}

func TestValidate(t *testing.T) {
	bad := []Job{
		{},
		{Inputs: []string{"a"}, Map: []string{"m"}, Reduce: []string{"r"}, Reducers: 0, WorkDir: "w", OutDir: "o"},
		{Inputs: []string{"a"}, Map: []string{"m"}, Reduce: []string{"r"}, Reducers: 3, WorkDir: "w", OutDir: "o", Partitioner: "range", SplitPoints: []string{"k"}},
		{Inputs: []string{"a"}, Map: []string{"m"}, Reduce: []string{"r"}, Reducers: 3, WorkDir: "w", OutDir: "o", Partitioner: "range", SplitPoints: []string{"m", "c"}},
		{Inputs: []string{"a"}, Map: []string{"m"}, Reduce: []string{"r"}, Reducers: 1, WorkDir: "w", OutDir: "o", Partitioner: "modulo"},
	}
	for i, job := range bad {
		if job.Validate() == nil {
			t.Errorf("job %d should be rejected", i)
		}
	}
}
