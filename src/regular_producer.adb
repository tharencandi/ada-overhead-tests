with Ada.Real_Time;
with Ada.Synchronous_Task_Control;
with Ada.Exceptions; use Ada.Exceptions;
with On_Call_Producer;
with Interfaces; use Interfaces;
with System;

with Cortex_M.NVIC;                  use Cortex_M.NVIC;
with STM32.Device;                   use STM32.Device;
with STM32.EXTI;                     use STM32.EXTI;
with STM32.Board;                    use STM32.Board;
with GNAT.IO; 

package body Regular_Producer is
   
   -- EXTI line for interrupt generation
   Line : constant External_Line_Number := EXTI_Line_0;  -- user button line on Disco
   
   -- DWT CYCCNT register for cycle counting
   DWT_CYCCNT : Unsigned_32
     with Volatile,
          Address => System'To_Address (16#E0001004#);
   
   -- Global variables for GDB-based measurement (no semihosting overhead)
   Current_Jitter : Integer := 0
     with Export, Convention => C, External_Name => "current_jitter";
   
   Sample_Counter : Unsigned_32 := 0
     with Export, Convention => C, External_Name => "sample_counter";
   
   Max_Samples : constant Unsigned_32 := 200;
   
   -- Dummy procedure for GDB breakpoint
   procedure Breakpoint_Here
     with Export, Convention => C, External_Name => "breakpoint_here";
   
   procedure Breakpoint_Here is
   begin
      null;  -- GDB will break here
   end Breakpoint_Here;
   
   procedure Regular_Producer_Operation 
     (Iteration : Unsigned_32;
      Start_Cycles : Unsigned_32;
      Period_Cycles : Unsigned_32) 
   is
      Expected : constant Unsigned_32 := Start_Cycles + (Iteration * Period_Cycles);
      Now_Cycles : constant Unsigned_32 := DWT_CYCCNT;
      Jitter : Integer;
   begin
      -- Compute jitter as signed difference
      Jitter := Integer (Now_Cycles - Expected);
      
      -- Store jitter in global variable instead of printing (no semihosting overhead)
      Current_Jitter := Jitter;
      Sample_Counter := Sample_Counter + 1;
      
      -- Call breakpoint procedure so GDB can capture the value
      Breakpoint_Here;
      
      -- Activate other task and generate interrupt (matches RTIC)
      Ada.Synchronous_Task_Control.Set_True (On_Call_Producer.SO);
      Enable_External_Interrupt (Line, Interrupt_Rising_Edge);
      Generate_SWI (Line);
   end Regular_Producer_Operation;
   
   task Regular_Producer
      with Priority => 5,
              Storage_Size => 512;
   
   task body Regular_Producer is
      use Ada.Real_Time;
      Period    : constant Time_Span := Milliseconds (1);
      Period_Cycles : constant Unsigned_32 := 180_000;  -- 180 MHz / 1000 Hz = 180k cycles per 1ms
      Next_Release : Time;
      Start_Time : Time;
      Start_Cycles : Unsigned_32;
      Iteration : Unsigned_32 := 0;
   begin
      GNAT.IO.Put_Line ("Regular_Producer starting...");
      
      -- Capture stable baseline (matches RTIC: start time and start cycles captured together)
      Start_Time := Clock;
      Start_Cycles := DWT_CYCCNT;
      Next_Release := Start_Time;  -- First release is AT start time, not after period
      
      -- Periodic execution loop (matches RTIC structure exactly)
      loop
         -- Exit after collecting Max_Samples
         exit when Sample_Counter >= Max_Samples;
         
         -- Increment next release time (matches RTIC: next += period)
         Next_Release := Next_Release + Period;
         
         -- Increment iteration counter (matches RTIC: iter += 1)
         Iteration := Iteration + 1;
         
         -- Wait for next release (matches RTIC: delay_until(next).await)
         delay until Next_Release;
         
         -- Execute the periodic operation immediately after waking
         Regular_Producer_Operation (Iteration, Start_Cycles, Period_Cycles);
      end loop;
      
      GNAT.IO.Put_Line ("Regular_Producer completed sample collection");
      
   exception
      when E : others =>
         GNAT.IO.Put_Line ("EXCEPTION in Regular_Producer:");
         GNAT.IO.Put_Line (Exception_Name (E));
         GNAT.IO.Put_Line (Exception_Message (E));
         loop
            delay until Clock + Seconds (10);
         end loop;
   end Regular_Producer;
end Regular_Producer;
