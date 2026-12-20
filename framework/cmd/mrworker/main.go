// mrworker asks a coordinator for tasks until the job is done.
//
//	mrworker -coordinator http://127.0.0.1:7700 -name w1 [-crash 0.1] [-stall 0.2 -stall-ms 2000] [-slow-ms 500] [-seed 1]
package main

import (
	"flag"
	"fmt"
	"math/rand"
	"os"
	"time"

	"mapreduce/mr"
)

func main() {
	coordinator := flag.String("coordinator", "http://127.0.0.1:7700", "the coordinator's address")
	name := flag.String("name", "", "this worker's name; also the name of its directory for intermediate files")
	crash := flag.Float64("crash", 0, "probability of dying at each checkpoint inside a task")
	stall := flag.Float64("stall", 0, "probability that a task sleeps for -stall-ms before starting")
	stallMs := flag.Int("stall-ms", 1000, "how long a stalled task sleeps")
	slowMs := flag.Int("slow-ms", 0, "sleep this long in every task")
	seed := flag.Int64("seed", time.Now().UnixNano(), "seed for the injected faults")
	flag.Parse()
	if *name == "" {
		fmt.Fprintln(os.Stderr, "mrworker: -name is required")
		os.Exit(2)
	}
	worker := mr.Worker{Name: *name, Coordinator: *coordinator, Faults: mr.Faults{
		CrashProbability: *crash, StallProbability: *stall, Stall: time.Duration(*stallMs) * time.Millisecond,
		Slow: time.Duration(*slowMs) * time.Millisecond, Random: rand.New(rand.NewSource(*seed))}}
	worker.Run()
}
