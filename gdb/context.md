General Runtime Overheads
- Worst_ISR_Switch 
- Worst_Context_Switch
- sys_tick timer
- delay_until

Protected Object Operation Overheads
- PO entries, waits, exits...
- overrun_detection -> captured with system_overhead

from the runtime readme:
The Ravenscar runtime libraries use the SysTick interrupt to implement Ada semantics for time, i.e., delay statements and package Ada.Real_Time. 
- The SysTick interrupt handler runs at highest priority. 
- See procedure Sys_Tick_Handler in package body System.BB.CPU_Primitives (gnat/s-bbcppr.adb) 
	- which calls through to the handler in the trap vectors only when necessary for the sake of efficiency.
	- -> what does it do otherwise?

From Christian:
- See code in System.BB.Board_Support.Initialize_Board. This subprogram installs two trap handlers:
	- Install_Trap_Handler (Timer_Interrupt_Handler'Address, Sys_Tick_Vector);
		- This hooks Timer_Interrupt_Handler to the hardware interrupt when the tick becomes 0, and is therefore the piece of code that runs when a hardware tick occurs.
	- Install_Trap_Handler (Interrupt_Handler'Address, Interrupt_Request_Vector);

- Also check System.BB.CPU_Primitives.Interrupt_Request_Handler and Sys_Tick_Handler, where the Context_Switch is performed.
- And System.BB.Time.Delay_Until
- And System.BB.Time.Alarm_Handler


The Paper:

System Timer Worst Overhead:
- Defined in the System.BB.Board_Support package 
- measured as the time taken to execute the Timer_Interrupt_Handler, the trap handler defined in the same package for the Sys_Tick trap.

Worst ISR switch (Interrupt service routine overhead)
- Measured as the time taken to run the Interrupt_Handler in **System.BB.Board_Support** package
- NOT counting the execution time of the application interrupt handler (in application, the handler)

Context switch overhead
- time to set the context switch interrupt Pend_SV as pending AND the execution time of Pend_SV_Handler in System.BB_Primitives.Context_Switch_Trigger package
	- saves the registers of active context and restores the ones of the new context
- on CORTEX-M4 the switch requires triggering of a trap and then PEN_SV trap handler
	- which trap? why?

Now runtime code can have different naming and files, so lets investigate:

Sys_Tick_Handler: 
Exported as __gnat_sys_tick_trap
start line 449 of gnarl/s-bbcppr.adb
end line 476
``` ada
----------------------
   -- Sys_Tick_Handler --
   ----------------------

   procedure Sys_Tick_Handler is
      Max_Alarm_Interval : constant Timer_Interval := Timer_Interval'Last / 2;
      Now : constant Timer_Interval := Timer_Interval (Read_Clock);

   begin
      --  The following allows max. efficiency for "useless" tick interrupts

      if Alarm_Time - Now <= Max_Alarm_Interval then

         --  Alarm is still in the future, nothing to do, so return quickly

         return;
      end if;

      Alarm_Time := Now + Max_Alarm_Interval;

      --  Call the alarm handler

      Trap_Handlers (Sys_Tick_Vector)(Sys_Tick_Vector);

      --  The interrupt handler may have scheduled a new task

      if Context_Switch_Needed then
         Context_Switch;
      end if;

      Enable_Interrupts (Running_Thread.Active_Priority);
   end Sys_Tick_Handler;


```

Interrupt_Request_Handler
Exported as __gnat_irq_trap
start line 386 of gnarl/s-bbcppr.adb
end line 421
```ada
----------------------------------
   -- Interrupt_Request_Handler -- --
   ----------------------------------

   procedure Interrupt_Request_Handler is
   begin
      --  Call the handler (System.BB.Interrupts.Interrupt_Wrapper)

      Trap_Handlers (Interrupt_Request_Vector)(Interrupt_Request_Vector);

      --  The handler has changed the current priority (BASEPRI), although
      --  being useless on ARMv7m. We need to revert it.

      --  The interrupt handler may have scheduled a new task, so we need to
      --  check whether a context switch is needed.

      if Has_OS_Extensions then
         if Context_Switch_Needed then

            --  Perform a context switch because the currently executing thread
            --  is no longer the one with the highest priority.

            --  No need to update execution time. Already done in the wrapper.

            --  Note that the following context switch is not immediate, but
            --  will only take effect after interrupts are enabled.

            Context_Switch;
         end if;
      else
         --  When OS extensions are not available, the context switch will be
         --  handled in the lower level trap handler:
         --  __gnat_irq_trap_without_os_extensions
         null;
      end if;

      --  Restore interrupt masking of interrupted thread

      Enable_Interrupts (Running_Thread.Active_Priority);
   end Interrupt_Request_Handler;
```



context switching is two things
context_switch which then triggers interrupt for SV_handler
start is line 337
end is line 348
```Ada
--------------------
   -- Context_Switch --
   --------------------

   procedure Context_Switch is
   begin
      --  Interrupts must be disabled at this point

      pragma Assert (PRIMASK = 1);

      Trigger_Context_Switch;

      --  Memory must be clobbered, as task switching causes a task to signal,
      --  which means its memory changes must be visible to all other tasks.
      Asm ("", Volatile => True, Clobber => "memory");
   end Context_Switch;
```


pend_sv_handler is in a different file
gnarl/s-bcpcst.adb
line 91 
(System.BB.CPU_Primitives.Context_Switch_Trigger;)

```
---------------------
   -- Pend_SV_Handler --
   ---------------------

   procedure Pend_SV_Handler is
   begin
      --  At most one instance of this handler can run at a time, and
      --  interrupts will preserve all state, so interrupts can be left
      --  enabled. Note the invariant that at all times the active context is
      --  in the ("__gnat_running_thread_table"). Only this handler may update
      --  that variable.

      Asm
        (Template =>
         "ldr r2,=__gnat_running_thread_table" & NL &
         "mrs  r12, PSP "     & NL & -- Retrieve current PSP
         "ldr  r3, [r2]"      & NL & -- Load address of running context buffer

         --  If floating point is enabled, we may have to save the non-volatile
         --  floating point registers, and save bit 4 of the LR register, as
         --  this will indicate whether the floating point context was saved
         --  or not.

         (if No_Floating_Point then "" -- No FP context to save
          else
            "tst  lr, #16"            & NL &  -- if FPCA flag was set,
            "itte  eq"                & NL &  -- then
            "vstmdbeq r12!,{s16-s31}" & NL &  --   save FP context below PSP
            "addeq  r12, #1"          & NL &  --   save flag in bit 0 of PSP
            "subne  lr, #16"          & NL) & -- else set FPCA flag in LR

         --  Store R4-R11 and PSP (stored in R12) in the context buffer. The
         --  context buffer is not on the stack.
         (if Is_ARMv6m then
              --  Save context using armv6-m instructions
              "stm  r3!, {r4-r7}"     & NL &
              "mov  r4, r8"           & NL &
              "mov  r5, r9"           & NL &
              "mov  r6, r10"          & NL &
              "mov  r7, r11"          & NL &
              "stm  r3!, {r4-r7}"     & NL &
              "mov  r4, r12"          & NL &
              "stm  r3!, {r4}"        & NL
         else
              "stm  r3, {r4-r12}"     & NL) & -- Save context

         "ldr  r3,=first_thread_table" & NL &
         "ldr  r3, [r3]"  & NL & -- Load address of new context
         "str  r3, [r2]"  & NL & -- Update value of __gnat_running_thread_table

         --  Load R4-R11 and PSP (stored in R12) from the new context buffer
         (if Is_ARMv6m then
                --  Load context using armv6-m instructions
                "movs r2, #0x20"  & NL &
                "add  r2, r3, r2" & NL &  -- Move R2 where PSP is stored in
                                    NL &  -- the context buffer.
                "ldr  r4, [r2]"   & NL &  -- Load PSP from context buffer
                "mov  r12, r4"    & NL &  -- Set new stack

                "movs r2, #0x10"    & NL &
                "add  r2, r3, r2"   & NL & -- Move R2 where R8 is stored
                "ldm  r2!, {r4-r7}" & NL & -- Load R8-R11 from context buffer
                "mov  r8,  r4"      & NL &
                "mov  r9,  r5"      & NL &
                "mov  r10, r6"      & NL &
                "mov  r11, r7"      & NL &

                "mov  r2, r3" & NL & -- Move R2 where R4 is stored in
                                NL & -- the context buffer.
                "ldm  r2!, {r4-r7}" & NL   -- Load R4-R7 from context buffer
         else
                "ldm  r3, {r4-r12}" & NL) & -- Load context and new PSP

         --  If floating point is enabled, check bit 0 of PSP to see if we
         --  need to restore the floating point context.

         (if No_Floating_Point then ""     -- No FP context to restore
          else
            "tst  r12, #1"            & NL &  -- if FPCA was set,
            "itte  ne"                & NL &  -- then
            "subne r12, #1"           & NL &  --   remove flag from PSP
            "vldmiane r12!,{s16-s31}" & NL &  --   Restore FP context
            "addeq lr, #16"           & NL) & -- else clear FPCA flag in LR

         --  Finally, update PSP and perform the exception return

         "msr  PSP, r12" & NL &        -- Update PSP
         "bx   lr",                    -- return to caller
         Volatile => True);
   end Pend_SV_Handler;

```


Function Name,Start Address,Return Instruction,Return Address
system.bb.cpu_primitives.context_switch_trigger.trigger_context_switch,0x08056bd8,0x08056be8 (bx lr),0x08056bec
__gnat_pend_sv_trap,0x08056bec,0x08056c2a (bx lr),0x08056c2c
__gnat_irq_trap,0x08055c3c,"0x08055c76 (pop {r3, pc})",0x08055c78
__gnat_sys_tick_trap,0x08055c94,"0x08055ce4 (pop {r3, pc})",0x08055ce6