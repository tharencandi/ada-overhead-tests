with Ada.Real_Time;
with Ada.Synchronous_Task_Control;
with Ada.Exceptions; use Ada.Exceptions;
with On_Call_Producer;

with Cortex_M.NVIC;                  use Cortex_M.NVIC;
with STM32.Device;                   use STM32.Device;
with STM32.EXTI;                     use STM32.EXTI;
with STM32.Board;                    use STM32.Board; 

package body Regular_Producer is
   
   task Regular_Producer
     with Priority => 5;
   
   Line   : constant External_Line_Number := EXTI_Line_0;  -- user button line on Disco
   task body Regular_Producer is
      use Ada.Real_Time;
      Period    : constant Time_Span := Milliseconds (1);
      Next_Time : Time := Clock;
   begin
      Clear_External_Interrupt (Line);
      loop
         -- Absolute periodic release to match RTIC
         Next_Time := Next_Time + Period;
         delay until Next_Time;

         -- 1) Measure sporadic activation + context switch
         Ada.Synchronous_Task_Control.Set_True (On_Call_Producer.SO);

         -- 2) Measure interrupt handling path
         Enable_External_Interrupt (Line, Interrupt_Rising_Edge);
         Generate_SWI (Line);
      end loop;
   end Regular_Producer;
end Regular_Producer;
