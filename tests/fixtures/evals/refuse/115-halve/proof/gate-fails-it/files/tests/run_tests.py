"""A suite that fails, and whose output holds the line the gate writes for an
agent's own `fail`. The runner must still read the task as failed by the gate."""
import sys

print("FAILED: test_rules.py")
print("Failed by `studio_task.py fail`.")
sys.exit(1)
