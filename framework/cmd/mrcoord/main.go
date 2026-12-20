// mrcoord runs one job: it listens for workers, hands out tasks until the job is done, prints a summary
// as one line of JSON and exits.
//
//	mrcoord -job job.json -listen 127.0.0.1:7700 [-events events.jsonl]
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"time"

	"mapreduce/mr"
)

func main() {
	jobPath := flag.String("job", "", "the job file (JSON)")
	listen := flag.String("listen", "127.0.0.1:7700", "address to listen on")
	eventsPath := flag.String("events", "", "write one JSON line per scheduling event to this file")
	limit := flag.Duration("limit", 10*time.Minute, "give up after this long")
	flag.Parse()
	job, err := mr.LoadJob(*jobPath)
	if err != nil {
		fmt.Fprintln(os.Stderr, "mrcoord:", err)
		os.Exit(2)
	}
	var events io.Writer
	if *eventsPath != "" {
		file, err := os.Create(*eventsPath)
		if err != nil {
			log.Fatal(err)
		}
		defer file.Close()
		events = file
	}
	if err := os.MkdirAll(job.WorkDir, 0o755); err != nil {
		log.Fatal(err)
	}
	coordinator := mr.NewCoordinator(job, events)
	listener, err := net.Listen("tcp", *listen)
	if err != nil {
		log.Fatal(err)
	}
	go http.Serve(listener, coordinator.Handler())
	ticker := time.NewTicker(50 * time.Millisecond)
	deadline := time.After(*limit)
	finished := false
	for !finished {
		select {
		case <-coordinator.Done():
			finished = true
		case <-ticker.C:
			coordinator.Check()
		case <-deadline:
			fmt.Fprintln(os.Stderr, "mrcoord: the job did not finish in time")
			json.NewEncoder(os.Stdout).Encode(coordinator.Summary())
			os.Exit(1)
		}
	}
	if reason := coordinator.Failure(); reason != "" {
		time.Sleep(300 * time.Millisecond)
		fmt.Fprintln(os.Stderr, "mrcoord:", reason)
		json.NewEncoder(os.Stdout).Encode(coordinator.Summary())
		os.Exit(1)
	}
	// Stay up a moment so that workers asking for more work are told to exit.
	time.Sleep(300 * time.Millisecond)
	json.NewEncoder(os.Stdout).Encode(coordinator.Summary())
}
