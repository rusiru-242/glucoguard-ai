import { Alert } from "@/components/ui/alert";
import { describeError } from "@/lib/errors";

export function ProblemAlert({ error }: { error: unknown }) {
  const d = describeError(error);
  return (
    <Alert tone="error" title={d.title}>
      <p>{d.detail}</p>
      {d.fields.length ? (
        <ul className="mt-2 list-disc pl-5">
          {d.fields.slice(0, 10).map((f) => (
            <li key={f}>{f}</li>
          ))}
        </ul>
      ) : null}
    </Alert>
  );
}
