import type { ReactNode } from "react";

export default function WorkspaceHeading({ title, description, roleLabel, children, dashboard = false }: {
  title: ReactNode;
  description: ReactNode;
  roleLabel?: string;
  children?: ReactNode;
  dashboard?: boolean;
}) {
  return (
    <header className={dashboard ? "workspace-hero workspace-hero-dashboard" : "workspace-hero"}>
      <div className="workspace-container workspace-hero-inner">
        <div>
          {roleLabel && <span className="workspace-role">{roleLabel}</span>}
          <h1>{title}</h1>
          <p>{description}</p>
        </div>
        {children}
      </div>
    </header>
  );
}
