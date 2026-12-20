package mr

import (
	"fmt"
	"math/rand"
	"os"
	"path/filepath"
	"sort"
	"testing"
)

func TestParseRecord(t *testing.T) {
	cases := map[string]Record{"a\tb": {"a", "b"}, "a": {"a", ""}, "a\tb\tc": {"a", "b\tc"}, "\tb": {"", "b"}}
	for line, want := range cases {
		if got := ParseRecord(line); got != want {
			t.Errorf("%q: got %+v, want %+v", line, got, want)
		}
	}
}

func TestHashPartitionMatchesFNV1a(t *testing.T) {
	// Values of 32-bit FNV-1a from the reference test suite; pymr/reference.py uses the same function.
	known := map[string]uint32{"": 0x811c9dc5, "a": 0xe40c292c, "foobar": 0xbf9cf968}
	for key, hash := range known {
		for _, reducers := range []int{1, 4, 7} {
			job := Job{Reducers: reducers, Partitioner: "hash"}
			if got := job.Partition(key); got != int(hash%uint32(reducers)) {
				t.Errorf("%q with %d reducers: got %d", key, reducers, got)
			}
		}
	}
}

func TestRangePartition(t *testing.T) {
	job := Job{Reducers: 3, Partitioner: "range", SplitPoints: []string{"g", "p"}}
	for key, want := range map[string]int{"": 0, "a": 0, "fzz": 0, "g": 1, "h": 1, "ozz": 1, "p": 2, "zebra": 2} {
		if got := job.Partition(key); got != want {
			t.Errorf("%q: got %d, want %d", key, got, want)
		}
	}
}

func TestMergeIsASortedUnion(t *testing.T) {
	random := rand.New(rand.NewSource(1))
	dir := t.TempDir()
	var all []Record
	var paths []string
	for f := 0; f < 7; f++ {
		var records []Record
		for i := random.Intn(200); i > 0; i-- { // some files are empty
			records = append(records, Record{fmt.Sprintf("k%03d", random.Intn(50)), fmt.Sprintf("v%d", random.Intn(10))})
		}
		SortRecords(records)
		path := filepath.Join(dir, fmt.Sprintf("f%d", f))
		file, _ := os.Create(path)
		WriteRecords(file, records)
		file.Close()
		all = append(all, records...)
		paths = append(paths, path)
	}
	sort.Slice(all, func(i, j int) bool { return all[i].Less(all[j]) })
	var merged []Record
	count, err := Merge(paths, func(r Record) error { merged = append(merged, r); return nil })
	if err != nil || int(count) != len(all) {
		t.Fatalf("count %d, want %d, err %v", count, len(all), err)
	}
	for i := range all {
		if merged[i] != all[i] {
			t.Fatalf("record %d: got %+v, want %+v", i, merged[i], all[i])
		}
	}
}

func TestMergeFailsBeforeEmittingWhenAFileIsMissing(t *testing.T) {
	dir := t.TempDir()
	good := filepath.Join(dir, "good")
	os.WriteFile(good, []byte("a\t1\n"), 0o644)
	emitted := 0
	_, err := Merge([]string{good, filepath.Join(dir, "missing")}, func(Record) error { emitted++; return nil })
	if err == nil || emitted != 0 {
		t.Fatalf("err %v, emitted %d: a missing input must fail the merge before any record goes out", err, emitted)
	}
}
