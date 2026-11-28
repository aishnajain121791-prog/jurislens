export interface PasswordRuleStatus {
  label: string;
  met: boolean;
}

export function evaluatePasswordRules(
  password: string,
  email?: string,
): PasswordRuleStatus[] {
  const localPart = email ? email.split("@", 1)[0].trim().toLowerCase() : "";
  return [
    { label: "At least 10 characters", met: password.length >= 10 },
    { label: "One uppercase letter", met: /[A-Z]/.test(password) },
    { label: "One lowercase letter", met: /[a-z]/.test(password) },
    { label: "One number", met: /\d/.test(password) },
    { label: "One special character", met: /[^A-Za-z0-9\s]/.test(password) },
    ...(localPart.length >= 3
      ? [
          {
            label: "Does not contain your email username",
            met: !password.toLowerCase().includes(localPart),
          },
        ]
      : []),
  ];
}
