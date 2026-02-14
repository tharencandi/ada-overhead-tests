with Ada.Synchronous_Task_Control; use Ada.Synchronous_Task_Control;

package On_Call_Producer is
   pragma Elaborate_Body;
   -- Suspension object used to release the sporadic task
   SO : Suspension_Object;
end On_Call_Producer;
