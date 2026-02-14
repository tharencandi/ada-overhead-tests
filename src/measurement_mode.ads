package Measurement_Mode is
   type Test_Kind is (Sporadic_Switch, Interrupt_Handling);

   -- Select the active test for this build:
   Test : constant Test_Kind := Sporadic_Switch;
end Measurement_Mode;