function Increment(x: int): int
{
  x + 1
}

function TwiceIncremented(x: int): int
{
  Increment(Increment(x))
}

method Main()
{
  assert TwiceIncremented(40) == 42;
}
