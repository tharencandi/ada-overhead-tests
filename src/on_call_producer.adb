with Ada.Synchronous_Task_Control; use Ada.Synchronous_Task_Control;

package body On_Call_Producer is

    task On_Call_Producer
       with Priority => 6,
               Storage_Size => 512;

   task body On_Call_Producer is
   begin
      loop
         Suspend_Until_True (SO);
         -- do sporadic work here (empty for overhead measurement)
      end loop;
   end On_Call_Producer;

end On_Call_Producer;
