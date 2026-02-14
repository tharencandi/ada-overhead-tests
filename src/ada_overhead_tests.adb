
with Simple_ISR;
with On_Call_Producer;
with Regular_Producer;

with GNAT.IO;
with Ada.Real_Time; use Ada.Real_Time;

procedure Ada_Overhead_Tests is
begin
   GNAT.IO.Put_Line ("Main started!");
   delay until Time_Last;
end Ada_Overhead_Tests;
