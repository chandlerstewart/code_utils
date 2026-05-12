from pydantic import BaseModel

from backendkit import BackendKit, Endpoint

kit = BackendKit()

task_log: list[str] = []


class Req(BaseModel):
    value: int = 0


class Res(BaseModel):
    value: int


@kit.endpoint("/bg-basic")
class BgBasicEndpoint(Endpoint[Req, Res]):
    async def handle(self, request: Req) -> Res:
        self.add_background_task(task_log.append, f"basic:{request.value}")
        return Res(value=request.value)


@kit.endpoint("/bg-multi")
class BgMultiEndpoint(Endpoint[Req, Res]):
    async def handle(self, request: Req) -> Res:
        self.add_background_task(task_log.append, "task-1")
        self.add_background_task(task_log.append, "task-2")
        return Res(value=request.value)


@kit.endpoint("/bg-auth")
class BgAuthEndpoint(Endpoint[Req, Res]):
    async def authenticate(self) -> None:
        self.add_background_task(task_log.append, "auth-task")

    async def handle(self, request: Req) -> Res:
        return Res(value=request.value)


async def test_background_task_runs_after_response():
    task_log.clear()
    result = await BgBasicEndpoint.call(Req(value=7))
    assert result.value == 7
    assert "basic:7" in task_log


async def test_multiple_background_tasks_all_run():
    task_log.clear()
    await BgMultiEndpoint.call(Req())
    assert "task-1" in task_log
    assert "task-2" in task_log


async def test_background_task_added_in_authenticate():
    task_log.clear()
    await BgAuthEndpoint.call(Req())
    assert "auth-task" in task_log


async def test_background_task_kwargs():
    results: dict = {}

    def store(key, value):
        results[key] = value

    @kit.endpoint("/bg-kwargs")
    class BgKwargsEndpoint(Endpoint[Req, Res]):
        async def handle(self, request: Req) -> Res:
            self.add_background_task(store, "x", value=42)
            return Res(value=request.value)

    await BgKwargsEndpoint.call(Req())
    assert results.get("x") == 42
