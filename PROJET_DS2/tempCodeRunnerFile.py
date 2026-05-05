import asyncio
from orchestrator.run_manager import RunManager
from workflow import scenario1, scenario2

async def main():
    choice = input("Choose scenario (1 or 2, f for failure inject): ")
    failure_prob = 0.3 if 'f' in choice else 0.0
    
    if choice in ['1', '1f']:
        task = scenario1.build_task()
    elif choice in ['2', '2f']:
        task = scenario2.build_task()
    else:
        print("Invalid")
        return

    manager = RunManager(failure_inject_prob=failure_prob)
    result = await manager.run(task)
    print("Final result:", result)

if __name__ == "__main__":
    asyncio.run(main())
