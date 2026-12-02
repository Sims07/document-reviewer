import type { ButtonHTMLAttributes } from "react";

export function Button({
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      className={["ds-button", className].filter(Boolean).join(" ")}
      {...props}
    />
  );
}
