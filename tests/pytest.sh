#!/bin/bash

echo "Running Unit tests"

pytest --random-order --cov=uorbtrade --cov-config=.coveragerc tests/
