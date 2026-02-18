package Ghost_Tasks is
   pragma Elaborate_Body;

   -- Adjust for scaling experiments (e.g., 0, 10, 25, 50)
   GHOST_TASKS : constant Natural := 25;

   -- Per-ghost stack size in bytes (minimal viable)
   GHOST_TASK_STACK_BYTES : constant := 64;
end Ghost_Tasks;
