interface Props {
  toolCall: {
    name: string;
    input: unknown;
    output?: string;
  };
}

export function ToolCallCard({ toolCall }: Props) {
  return (
    <div className="mb-2 bg-amber-50 border border-amber-200 rounded-lg p-3 text-xs">
      <div className="flex items-center gap-2 text-amber-700 font-medium mb-1">
        <span>🔧</span>
        <span className="uppercase tracking-wide">{toolCall.name}</span>
      </div>
      <div className="text-amber-600">
        <span className="text-amber-400">输入:</span>{' '}
        {typeof toolCall.input === 'string'
          ? toolCall.input
          : JSON.stringify(toolCall.input)}
      </div>
      {toolCall.output && (
        <div className="mt-1 text-amber-600">
          <span className="text-amber-400">输出:</span> {toolCall.output}
        </div>
      )}
    </div>
  );
}
