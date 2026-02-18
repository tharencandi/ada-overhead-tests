#!/bin/bash
# Automated Ada overhead experiment script using GDB breakpoint measurement
# Eliminates semihosting I/O overhead for accurate measurements

set -e

SAMPLES_PER_RUN=200
GHOST_TASK_COUNTS=(0 5 10 15 20 25)
RUN_DIR="measurements/run_$(date +%Y%m%d_%H%M%S)"
GHOST_TASKS_FILE="src/ghost_tasks.ads"
GDB_MEASURE_SCRIPT="gdb/measure_jitter.py"

mkdir -p "$RUN_DIR"

echo "========================================="
echo "Ada Overhead Experiment (GDB Method)"
echo "========================================="
echo "Output directory: $RUN_DIR"
echo "Samples per run: $SAMPLES_PER_RUN"
echo "Ghost task counts: ${GHOST_TASK_COUNTS[*]}"
echo ""

# Check if OpenOCD is running
if ! pgrep -x "openocd" > /dev/null; then
    echo "ERROR: OpenOCD is not running!"
    echo "Start it with: openocd -f openocd.cfg"
    exit 1
fi

echo "✓ OpenOCD is running"
echo ""

for n in "${GHOST_TASK_COUNTS[@]}"; do
    echo "----------------------------------------"
    echo "Running with $n ghost tasks..."
    echo "----------------------------------------"
    
    # Update GHOST_TASKS constant in ghost_tasks.ads
    echo "  Updating GHOST_TASKS to $n..."
    sed -i "s/^   GHOST_TASKS : constant Natural := [0-9]\+;/   GHOST_TASKS : constant Natural := $n;/" "$GHOST_TASKS_FILE"
    
    # Verify the change
    current=$(sed -n 's/^   GHOST_TASKS : constant Natural := \([0-9]\+\);.*/\1/p' "$GHOST_TASKS_FILE")
    if [ "$current" != "$n" ]; then
        echo "ERROR: Failed to update GHOST_TASKS (got $current, expected $n)"
        exit 1
    fi
    echo "  ✓ GHOST_TASKS set to $current"
    
    # Build the project
    echo "  Building..."
    if ! alr build > "$RUN_DIR/build_g${n}.log" 2>&1; then
        echo "ERROR: Build failed for GHOST_TASKS=$n"
        echo "See $RUN_DIR/build_g${n}.log for details"
        exit 1
    fi
    echo "  ✓ Build complete"
    
    # Flash the binary via OpenOCD (which is already running)
    echo "  Flashing binary via GDB..."
    if ! gdb-multiarch obj/ada_overhead_tests --batch --quiet \
        -ex "target extended-remote :3333" \
        -ex "monitor reset halt" \
        -ex "load" \
        -ex "monitor reset init" \
        > "$RUN_DIR/flash_g${n}.log" 2>&1; then
        echo "ERROR: Flashing failed for GHOST_TASKS=$n"
        echo "See $RUN_DIR/flash_g${n}.log for details"
        exit 1
    fi
    echo "  ✓ Flash complete"
    
    # Run GDB measurement
    echo "  Collecting $SAMPLES_PER_RUN samples via GDB..."
    OUTPUT_FILE="$RUN_DIR/jitter_g${n}.csv"
    
    # Clean up any old jitter files in parent measurements/ directory
    rm -f ../measurements/jitter_gdb_*.csv
    
    # Create a temporary GDB command file that runs the Python script with main()
    GDB_CMD_FILE=$(mktemp)
    cat > "$GDB_CMD_FILE" << 'GDBEOF'
source gdb/measure_jitter.py
python
import sys
main()
end
GDBEOF
    
    if ! gdb-multiarch obj/ada_overhead_tests --batch --quiet \
        --command="$GDB_CMD_FILE" \
        > "$RUN_DIR/gdb_g${n}.log" 2>&1; then
        echo "ERROR: GDB measurement failed for GHOST_TASKS=$n"
        echo "See $RUN_DIR/gdb_g${n}.log for details"
        rm -f "$GDB_CMD_FILE"
        exit 1
    fi
    
    rm -f "$GDB_CMD_FILE"
    
    # Find the jitter file that was just created (in parent measurements directory)
    CREATED_FILE=$(ls -t ../measurements/jitter_gdb_*.csv 2>/dev/null | head -1)
    
    if [ -z "$CREATED_FILE" ]; then
        echo "ERROR: No jitter file was created"
        exit 1
    fi
    
    # Move it to the run directory
    mv "$CREATED_FILE" "$OUTPUT_FILE"
    
    # Verify we got samples
    sample_count=$(tail -n +2 "$OUTPUT_FILE" | wc -l)
    echo "  ✓ Collected $sample_count samples"
    
    # Brief pause between runs
    sleep 1
done

echo ""
echo "========================================="
echo "Experiment Complete!"
echo "========================================="
echo "Results saved to: $RUN_DIR"
echo ""
echo "Files created:"
ls -1 "$RUN_DIR"/jitter_*.csv | while read f; do
    count=$(tail -n +2 "$f" | wc -l)
    echo "  $(basename "$f"): $count samples"
done

echo ""
echo "To analyze results, run:"
echo "  python3 analyze_results.py $RUN_DIR"
