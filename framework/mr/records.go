package mr

import (
	"bufio"
	"container/heap"
	"fmt"
	"hash/fnv"
	"io"
	"os"
	"sort"
	"strings"
)

// Record is one "key<TAB>value" line. A line without a tab is a key with an empty value.
type Record struct{ Key, Value string }

func ParseRecord(line string) Record {
	if i := strings.IndexByte(line, '\t'); i >= 0 {
		return Record{line[:i], line[i+1:]}
	}
	return Record{line, ""}
}

// Less orders records by key and then by value, both as bytes. Ordering the values too makes the input
// of every reduce call the same whichever map task finished first, so a job's output does not depend on
// scheduling.
func (r Record) Less(o Record) bool {
	if r.Key != o.Key {
		return r.Key < o.Key
	}
	return r.Value < o.Value
}

func SortRecords(records []Record) {
	sort.Slice(records, func(i, j int) bool { return records[i].Less(records[j]) })
}

func WriteRecords(w io.Writer, records []Record) (int64, error) {
	out := bufio.NewWriterSize(w, 1<<16)
	var bytes int64
	for _, r := range records {
		n, err := fmt.Fprintf(out, "%s\t%s\n", r.Key, r.Value)
		if err != nil {
			return bytes, err
		}
		bytes += int64(n)
	}
	return bytes, out.Flush()
}

// Partition says which reduce task a key belongs to.
func (j *Job) Partition(key string) int {
	if j.Partitioner == "range" {
		// The number of split points that are <= key: keys below the first point go to partition 0.
		return sort.Search(len(j.SplitPoints), func(i int) bool { return j.SplitPoints[i] > key })
	}
	h := fnv.New32a()
	h.Write([]byte(key))
	return int(h.Sum32() % uint32(j.Reducers))
}

// NewLineScanner reads lines of up to 64 MB.
func NewLineScanner(r io.Reader) *bufio.Scanner {
	s := bufio.NewScanner(r)
	s.Buffer(make([]byte, 1<<16), 64<<20)
	return s
}

type mergeSource struct {
	scanner *bufio.Scanner
	current Record
	file    *os.File
}

type mergeHeap []*mergeSource

func (h mergeHeap) Len() int            { return len(h) }
func (h mergeHeap) Less(i, j int) bool  { return h[i].current.Less(h[j].current) }
func (h mergeHeap) Swap(i, j int)       { h[i], h[j] = h[j], h[i] }
func (h *mergeHeap) Push(x interface{}) { *h = append(*h, x.(*mergeSource)) }
func (h *mergeHeap) Pop() interface{} {
	old := *h
	last := old[len(old)-1]
	*h = old[:len(old)-1]
	return last
}

// Merge writes the records of several sorted files to `emit` in sorted order. It holds one record per
// file in memory, so a reduce task can merge more data than fits in memory.
func Merge(paths []string, emit func(Record) error) (int64, error) {
	h := &mergeHeap{}
	defer func() {
		for _, s := range *h {
			s.file.Close()
		}
	}()
	// Open everything first: a missing file must fail the task before any output is produced.
	var opened []*mergeSource
	for _, path := range paths {
		file, err := os.Open(path)
		if err != nil {
			for _, s := range opened {
				s.file.Close()
			}
			return 0, err
		}
		opened = append(opened, &mergeSource{scanner: NewLineScanner(file), file: file})
	}
	for _, s := range opened {
		if s.scanner.Scan() {
			s.current = ParseRecord(s.scanner.Text())
			*h = append(*h, s)
		} else {
			s.file.Close()
		}
	}
	heap.Init(h)
	var count int64
	for h.Len() > 0 {
		s := (*h)[0]
		if err := emit(s.current); err != nil {
			return count, err
		}
		count++
		if s.scanner.Scan() {
			s.current = ParseRecord(s.scanner.Text())
			heap.Fix(h, 0)
		} else {
			if err := s.scanner.Err(); err != nil {
				return count, err
			}
			s.file.Close()
			heap.Pop(h)
		}
	}
	return count, nil
}
