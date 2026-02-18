
with Simple_ISR;
with On_Call_Producer;
with Regular_Producer;
with Ghost_Tasks;

with GNAT.IO;
with Ada.Real_Time; use Ada.Real_Time;

with Cortex_M.DWT;
with Cortex_M_SVD.DWT; use Cortex_M_SVD.DWT;

procedure Ada_Overhead_Tests is
begin
   GNAT.IO.Put_Line ("Main started!");
   
   -- Initialize DWT (Data Watchpoint and Trace) for cycle counting
   -- This matches RTIC: dcb.enable_trace() + dwt.enable_cycle_counter()
   Cortex_M.DWT.Enable_DWT_Unit;
   DWT_Periph.CTRL.CYCCNTENA := True;
   
   GNAT.IO.Put_Line ("DWT cycle counter enabled");
   
   delay until Time_Last;
end Ada_Overhead_Tests;
