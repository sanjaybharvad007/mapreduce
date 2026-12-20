"""Jobs on a real coordinator and worker processes. The claim under test, again and again: whatever
fails, the output files are byte for byte those of the single-process reference."""
import json
import subprocess

import pytest

from pymr import analysis, cluster, jobs, pagerank, reference, data

pytestmark = pytest.mark.cluster


def check(job, **run_options):
    expected = reference.run(job)
    result = cluster.run(job, **run_options)
    assert reference.read_output(job["out_dir"], job["reducers"]) == expected
    return result
