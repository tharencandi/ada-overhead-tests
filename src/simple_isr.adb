with STM32.EXTI;
with System;
with STM32.Board;
package body Simple_ISR is
   protected Handler
      with Interrupt_Priority => System.Interrupt_Priority'Last
   is
      procedure Signal; --  external interrupt entry
      pragma Attach_Handler (Signal,  STM32.Board.User_Button_Interrupt);
   end Handler;
   
   protected body Handler is
      procedure Signal is
      begin
         -- ISR-only test: keep minimal and do not release sporadic server
         STM32.EXTI.Clear_External_Interrupt (STM32.EXTI.EXTI_Line_0);
      end Signal;
   end Handler;
   
end Simple_ISR;
