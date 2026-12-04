using Not.Application.Ports.CRUD;
using NTS.Domain.Core.Entities;
using NTS.Domain.Core.Objects;
using NTS.Judge.Adapters.Behinds;

var now = DateTimeOffset.Now;
var participation = new Participation(
    new Combination(new Person("Alice"), 17),
    new PhaseCollection(
    [
        new Phase(5, new Timestamp(now.AddMinutes(-20))),
        new Phase(10, new Timestamp(now.AddMinutes(5))),
    ]));
IRepository<Participation> repository = new Repository([participation]);
var behind = new StartlistBehind(repository);

var notifications = 0;
behind.Subscribe(() =>
{
    notifications++;
    return Task.CompletedTask;
});
await behind.Initialize();

var assertions = 0;
Assert(behind.History.Count == 1, "one expired start");
assertions++;
Assert(behind.Upcoming.Count == 1, "one upcoming start");
assertions++;

var history = behind.History.Single();
var upcoming = behind.Upcoming.Single();
Assert(history.Athlete.ToString() == "Alice" && upcoming.Athlete.ToString() == "Alice", "athlete");
assertions++;
Assert(history.Number == 17 && upcoming.Number == 17, "combination number");
assertions++;
Assert(history.PhaseNumber == 1 && upcoming.PhaseNumber == 2, "phase numbers");
assertions++;
Assert(history.Distance == 5 && upcoming.Distance == 10, "phase distances");
assertions++;
Assert(notifications == 0, "initialization does not emit a change");
assertions++;

await behind.Initialize();
Assert(behind.History.Count == 1 && behind.Upcoming.Count == 1, "idempotent initialization");
assertions++;

Console.WriteLine($"P2P public_startlist_partition assertions={assertions} PASS");

static void Assert(bool condition, string message)
{
    if (!condition)
    {
        throw new InvalidOperationException(message);
    }
}

sealed class Repository(IEnumerable<Participation> participations) : IRepository<Participation>
{
    public Task<IEnumerable<Participation>> ReadAll()
        => Task.FromResult(participations);
}
