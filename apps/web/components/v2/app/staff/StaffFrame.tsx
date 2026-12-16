import type { ReactNode } from "react";

/** The console's two columns: the side menu and the work area (`main`). */
/** `alert`: one line above every screen's top bar (today only "the background worker has stopped"). */
export function StaffFrame({ menu, alert, children }: { menu: ReactNode; alert?: ReactNode; children: ReactNode }) {
  return (
    <div className="sc-app">
      {menu}
      <main className="sc-main" id="main">
        {alert}
        {children}
      </main>
    </div>
  );
}
