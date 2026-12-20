package mr

import (
	"bufio"
	"io"
)

func bufferedWriter(w io.Writer) *bufio.Writer { return bufio.NewWriterSize(w, 1<<16) }
