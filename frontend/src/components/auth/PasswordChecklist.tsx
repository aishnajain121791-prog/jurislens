import { Check, Circle } from "lucide-react";
import { evaluatePasswordRules } from "../../utils/passwordRules";

export function PasswordChecklist({
  password,
  email,
}: {
  password: string;
  email?: string;
}) {
  const rules = evaluatePasswordRules(password, email);

  return (
    <ul className="mt-2 space-y-1 rounded-md border border-border bg-elevated p-3">
      {rules.map((rule) => (
        <li
          key={rule.label}
          className={`flex items-center gap-2 text-xs ${
            rule.met ? "text-risk-low" : "text-ink-muted"
          }`}
        >
          {rule.met ? (
            <Check className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          ) : (
            <Circle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          )}
          <span>{rule.label}</span>
        </li>
      ))}
    </ul>
  );
}
