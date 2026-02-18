#!/usr/bin/env python3
"""
Test script to verify that exported Ada symbols can be found by GDB.
Run this after building the Ada project to verify the symbols are properly exported.
"""

import gdb
import sys

def test_symbols():
    """Test if required symbols can be found in the binary."""
    
    binary_path = "../obj/ada_overhead_tests"
    
    print("Loading binary...")
    try:
        gdb.execute(f"file {binary_path}", to_string=True)
        print(f"✓ Loaded: {binary_path}")
    except gdb.error as e:
        print(f"✗ Failed to load binary: {e}")
        return False
    
    print("\nTesting symbol resolution...")
    
    required_symbols = [
        ("current_jitter", "int"),
        ("sample_counter", "unsigned int"),
        ("breakpoint_here", "function")
    ]
    
    all_found = True
    
    for symbol_name, symbol_type in required_symbols:
        try:
            sym = gdb.lookup_global_symbol(symbol_name)
            
            if sym is None:
                print(f"✗ Symbol '{symbol_name}' NOT FOUND")
                all_found = False
            else:
                if symbol_type == "function":
                    print(f"✓ Symbol '{symbol_name}' found (function)")
                else:
                    addr = sym.value().address
                    print(f"✓ Symbol '{symbol_name}' found at address: {addr}")
        except gdb.error as e:
            print(f"✗ Error looking up '{symbol_name}': {e}")
            all_found = False
    
    print("\n" + "="*50)
    if all_found:
        print("SUCCESS: All required symbols found!")
        print("You can now use measure_jitter.py")
    else:
        print("FAILURE: Some symbols are missing!")
        print("\nTroubleshooting:")
        print("1. Make sure regular_producer.adb has been modified with:")
        print("   - Current_Jitter with Export, Convention => C")
        print("   - Sample_Counter with Export, Convention => C")
        print("   - Breakpoint_Here procedure with Export, Convention => C")
        print("2. Rebuild the project: alr build")
        print("3. Check that the exports are correct in the source code")
    print("="*50)
    
    return all_found

if __name__ == "__main__":
    try:
        success = test_symbols()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
