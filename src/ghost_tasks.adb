with Ada.Real_Time; use Ada.Real_Time;

package body Ghost_Tasks is

   Start_Time : constant Time := Clock;

   task type Ghost (ID : Positive) with 
      Storage_Size => GHOST_TASK_STACK_BYTES,
      Priority => 1;

   task body Ghost is
      Period    : constant Time_Span := Microseconds (1500);  -- Match RTIC: 1.5ms
      -- Stagger each ghost by 10 microseconds * ID to avoid synchronization
      Stagger   : constant Time_Span := Microseconds (10 * ID);
      Next_Time : Time := Start_Time + Stagger;
   begin
      loop
         Next_Time := Next_Time + Period;
         delay until Next_Time;
      end loop;
   end Ghost;

   G1  : Ghost (1);
   G2  : Ghost (2);
   G3  : Ghost (3);
   G4  : Ghost (4);
   G5  : Ghost (5);
   G6  : Ghost (6);
   G7  : Ghost (7);
   G8  : Ghost (8);
   G9  : Ghost (9);
   G10 : Ghost (10);
   G11 : Ghost (11);
   G12 : Ghost (12);
   G13 : Ghost (13);
   G14 : Ghost (14);
   G15 : Ghost (15);
   G16 : Ghost (16);
   G17 : Ghost (17);
   G18 : Ghost (18);
   G19 : Ghost (19);
   G20 : Ghost (20);
   G21 : Ghost (21);
   G22 : Ghost (22);
   G23 : Ghost (23);
   G24 : Ghost (24);
   G25 : Ghost (25);

end Ghost_Tasks;
