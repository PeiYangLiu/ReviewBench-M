using GraphQL;
using GraphQL.Types;
using GraphQL.Types.Relay;

var assertions = 0;
var schema = new Schema();
var query = new ObjectGraphType();

var outputField = query.Field(
    typeof(ConnectionType<GraphQLClrOutputTypeReference<OutputModel>>),
    "output");
var inputField = new FieldType
{
    Name = "input",
    Type = typeof(IntGraphType),
    Arguments = new QueryArguments(
        new QueryArgument(typeof(GraphQLClrInputTypeReference<InputModel>))
        {
            Name = "value",
        }),
};
query.AddField(inputField);

schema.Query = query;
schema.RegisterTypeMapping<OutputModel, OutputModelGraphType>();
schema.RegisterTypeMapping<InputModel, InputModelGraphType>();
schema.Initialize();

if (outputField.ResolvedType is not ConnectionType<OutputModelGraphType>)
{
    throw new InvalidOperationException(
        $"Unexpected output mapping: {outputField.ResolvedType?.GetType()}");
}
assertions++;

if (inputField.Arguments?[0].ResolvedType is not InputModelGraphType)
{
    throw new InvalidOperationException(
        $"Unexpected input mapping: {inputField.Arguments?[0].ResolvedType?.GetType()}");
}
assertions++;

if (schema.AllTypes["OutputModel"] is not OutputModelGraphType)
{
    throw new InvalidOperationException("Mapped output graph type was not registered.");
}
assertions++;

if (schema.AllTypes["InputModel"] is not InputModelGraphType)
{
    throw new InvalidOperationException("Mapped input graph type was not registered.");
}
assertions++;

Console.WriteLine($"P2P public_schema_type_mappings assertions={assertions} PASS");

public sealed class OutputModel
{
    public bool Value { get; set; }
}

public sealed class InputModel
{
    public string? Value { get; set; }
}

public sealed class OutputModelGraphType : ObjectGraphType<OutputModel>
{
    public OutputModelGraphType()
    {
        Name = "OutputModel";
        Field(x => x.Value);
    }
}

public sealed class InputModelGraphType : InputObjectGraphType<InputModel>
{
    public InputModelGraphType()
    {
        Name = "InputModel";
        Field(x => x.Value);
    }
}
