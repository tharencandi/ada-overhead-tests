#!/usr/bin/env python3
"""
GDB script to measure Ada delay_until jitter without semihosting overhead.
Uses breakpoints to capture jitter values stored in global variables.
"""

import gdb
import sys
import os
from datetime import datetime

class JitterMeasurement:
    def __init__(self, output_file, max_samples=200, binary_path=None):
        self.output_file = output_file
        self.max_samples = max_samples
        self.samples_collected = 0
        self.current_jitter_addr = None
        self.sample_counter_addr = None
        
        # Determine binary path
        if binary_path is None:
            # Default: relative to gdb/ directory
            script_dir = os.path.dirname(os.path.abspath(__file__))
            self.binary_path = os.path.join(script_dir, "../obj/ada_overhead_tests")
        else:
            self.binary_path = binary_path
        
    def setup(self):
        """Connect to OpenOCD and load the binary."""
        print("Connecting to OpenOCD...")
        try:
            gdb.execute("target extended-remote :3333", to_string=True)
            print("Connected to OpenOCD")
        except gdb.error as e:
            print(f"Failed to connect to OpenOCD: {e}")
            print("Make sure OpenOCD is running with: openocd -f openocd.cfg")
            sys.exit(1)
        
        # Load the binary
        print(f"Loading binary: {self.binary_path}")
        try:
            gdb.execute(f"file {self.binary_path}", to_string=True)
            gdb.execute("load", to_string=True)
            print("Binary loaded")
        except gdb.error as e:
            print(f"Failed to load binary: {e}")
            sys.exit(1)
        
        # Resolve symbol addresses
        print("Resolving symbol addresses...")
        try:
            current_jitter_sym = gdb.lookup_global_symbol("current_jitter")
            sample_counter_sym = gdb.lookup_global_symbol("sample_counter")
            
            if current_jitter_sym is None:
                print("ERROR: Symbol 'current_jitter' not found!")
                print("Make sure the Ada code has been compiled with the exported variables.")
                sys.exit(1)
            
            if sample_counter_sym is None:
                print("ERROR: Symbol 'sample_counter' not found!")
                sys.exit(1)
            
            self.current_jitter_addr = current_jitter_sym.value().address
            self.sample_counter_addr = sample_counter_sym.value().address
            
            print(f"  current_jitter at: {self.current_jitter_addr}")
            print(f"  sample_counter at: {self.sample_counter_addr}")
            
        except gdb.error as e:
            print(f"Failed to resolve symbols: {e}")
            sys.exit(1)
        
        # Set breakpoint on breakpoint_here function
        print("Setting breakpoint on breakpoint_here...")
        try:
            bp = BreakpointHandler(self)
            print(f"Breakpoint set on 'breakpoint_here'")
        except gdb.error as e:
            print(f"Failed to set breakpoint: {e}")
            sys.exit(1)
        
        # Open output file
        print(f"Writing measurements to: {self.output_file}")
        self.output_handle = open(self.output_file, 'w')
        self.output_handle.write("sample,cycles\n")
        
    def read_variable(self, gdb_value):
        """Read a variable value from a GDB value object."""
        try:
            # Dereference the GDB value and convert to int
            return int(gdb_value.dereference())
        except gdb.error as e:
            print(f"Failed to read variable: {e}")
            return None
    
    def on_breakpoint_hit(self):
        """Called when breakpoint is hit. Read and record jitter value."""
        # Read the current values
        jitter = self.read_variable(self.current_jitter_addr)
        counter = self.read_variable(self.sample_counter_addr)
        
        if jitter is not None and counter is not None:
            # Write to output file
            self.output_handle.write(f"{counter},{jitter}\n")
            self.samples_collected = counter
            
            # Print progress every 50 samples
            if counter % 50 == 0:
                print(f"Collected {counter}/{self.max_samples} samples...")
        
        # Check if we're done
        if self.samples_collected >= self.max_samples:
            return False  # Stop execution
        
        return True  # Continue execution
    
    def run(self):
        """Start execution and collect samples."""
        print(f"Starting execution (collecting {self.max_samples} samples)...")
        print("Press Ctrl+C to stop early if needed.")
        
        try:
            # Continue execution (breakpoint handler will be called automatically)
            gdb.execute("continue", to_string=False)
        except gdb.error as e:
            # This is expected when we stop after max samples
            pass
        except KeyboardInterrupt:
            print("\nMeasurement interrupted by user")
        
        # Close output file
        self.output_handle.close()
        print(f"\nDONE: Collected {self.samples_collected} samples")
        print(f"Results written to: {self.output_file}")
        
    def cleanup(self):
        """Clean up resources."""
        if hasattr(self, 'output_handle') and not self.output_handle.closed:
            self.output_handle.close()


class BreakpointHandler(gdb.Breakpoint):
    """Custom breakpoint handler for the breakpoint_here function."""
    
    def __init__(self, measurement):
        super().__init__("breakpoint_here")
        self.measurement = measurement
        self.silent = True  # Don't print breakpoint hit messages
    
    def stop(self):
        """Called when breakpoint is hit. Return True to stop, False to continue."""
        should_continue = self.measurement.on_breakpoint_hit()
        
        if not should_continue:
            # Stop execution
            print("\nMax samples reached, stopping...")
            return True
        
        # Continue execution (don't stop at this breakpoint)
        return False


def main():
    # Parse command line arguments
    if len(sys.argv) > 1:
        output_file = sys.argv[1]
    else:
        # Generate default filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = f"../measurements/jitter_gdb_{timestamp}.csv"
    
    # Create measurements directory if it doesn't exist
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    
    # Create measurement object
    measurement = JitterMeasurement(output_file)
    
    try:
        # Setup GDB connection and breakpoints
        measurement.setup()
        
        # Run the measurement
        measurement.run()
        
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
    finally:
        measurement.cleanup()
        gdb.execute("quit")


# Run the main function when script is executed
if __name__ == "__main__":
    main()
