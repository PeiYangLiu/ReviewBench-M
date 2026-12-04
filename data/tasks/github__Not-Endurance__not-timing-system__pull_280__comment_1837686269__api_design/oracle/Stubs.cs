using System.Collections;
using System.Timers;

namespace Not.Application.Ports.CRUD
{
    public interface IRepository<T>
    {
        Task<IEnumerable<T>> ReadAll();
    }
}

namespace Not.Application.Adapters.Behinds
{
    public abstract class ObservableBehind
    {
        private bool _initialized;
        private event Func<Task>? Changed;

        protected abstract Task<bool> PerformInitialization(params IEnumerable<object> arguments);

        protected void EmitChange()
        {
            foreach (var handler in Changed?.GetInvocationList().Cast<Func<Task>>() ?? [])
            {
                handler().GetAwaiter().GetResult();
            }
        }

        public async Task Initialize(params IEnumerable<object> arguments)
        {
            if (!_initialized)
            {
                _initialized = await PerformInitialization(arguments);
            }
        }

        public void Subscribe(Func<Task> action) => Changed += action;
    }
}

namespace NTS.Judge.Blazor.Ports
{
    public interface IStartlistBehind
    {
    }

    public interface IStartlistUpcoming
    {
    }

    public interface IStartlistHistory
    {
    }
}

namespace NTS.Judge.Factories
{
    public static class TimerFactory
    {
        public static System.Timers.Timer CreateTimer(
            double interval,
            ElapsedEventHandler handler,
            Func<bool> predicate)
        {
            var timer = new System.Timers.Timer(interval);
            timer.Elapsed += handler;
            return timer;
        }
    }
}

namespace Not.Exceptions
{
    public sealed class ExceptionNamespaceMarker
    {
    }
}

namespace NTS.Domain
{
    public static class GuardHelper
    {
        public static void ThrowIfDefault<T>(T value)
        {
            if (value is null)
            {
                throw new InvalidOperationException();
            }
        }
    }
}

namespace NTS.Domain.Objects
{
    public static class DoubleExtension
    {
        public static double FloorWholeNumberToTens(this double value) => value;
    }
}

namespace Not.Localization
{
    public static class LocalizationExtensions
    {
        public static string Localize(this string value) => value;
    }
}

namespace NTS.Domain.Core.Objects
{
    public static class CoreDoubleExtension
    {
        public static double FloorWholeNumberToTens(this double value) => value;
    }

    public abstract record DomainObject
    {
        protected static string Combine(params object?[] values)
            => string.Join(", ", values);
    }

    public sealed record Person(string Value)
    {
        public override string ToString() => Value;
    }

    public sealed class Timestamp
    {
        public Timestamp(DateTime value)
            : this(new DateTimeOffset(value))
        {
        }

        public Timestamp(DateTimeOffset value)
        {
            DateTime = value;
        }

        public DateTimeOffset DateTime { get; }

        public static Timestamp Now() => new(DateTimeOffset.Now);

        public static TimeSpan operator -(Timestamp left, Timestamp right)
            => left.DateTime - right.DateTime;

        public static bool operator >(Timestamp left, Timestamp right)
            => left.DateTime > right.DateTime;

        public static bool operator <(Timestamp left, Timestamp right)
            => left.DateTime < right.DateTime;
    }

    public sealed class Combination(Person name, int number)
    {
        public Person Name { get; } = name;
        public int Number { get; } = number;
    }

    public sealed class Phase(double length, Timestamp? startTime)
    {
        public double Length { get; } = length;
        public Timestamp? StartTime { get; } = startTime;
    }

    public sealed class PhaseCollection(IReadOnlyList<Phase> phases) : IEnumerable<Phase>
    {
        public double Distance => phases.Sum(phase => phase.Length);
        public Phase Current => phases[0];
        public Phase this[int index] => phases[index];
        public int IndexOf(Phase phase)
        {
            for (var index = 0; index < phases.Count; index++)
            {
                if (ReferenceEquals(phases[index], phase))
                {
                    return index;
                }
            }
            return -1;
        }
        public int NumberOf(Phase phase) => IndexOf(phase) + 1;
        public IEnumerator<Phase> GetEnumerator() => phases.GetEnumerator();
        IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
    }
}

namespace NTS.Domain.Core.Entities
{
    using NTS.Domain.Core.Objects;
    using NTS.Domain.Core.Objects.Payloads;

    public sealed class Participation(Combination combination, PhaseCollection phases)
    {
        public static readonly DomainEvent<PhaseCompleted> PHASE_COMPLETED_EVENT = new();

        public Combination Combination { get; } = combination;
        public PhaseCollection Phases { get; } = phases;
        public bool IsEliminated() => false;
    }

    public sealed class DomainEvent<T>
    {
        public void Subscribe(Action<T> handler)
        {
        }
    }
}

namespace NTS.Domain.Core.Objects.Payloads
{
    using NTS.Domain.Core.Entities;

    public sealed class PhaseCompleted(Participation participation)
    {
        public Participation Participation { get; } = participation;
    }
}
