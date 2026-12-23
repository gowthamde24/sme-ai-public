"use client";

import dynamic from "next/dynamic";
import { useEffect, type ComponentProps } from "react";

import type { CreateCompanyForm as Form } from "./create-company-form";

/**
 * The records tabs' "Add a company" form (CreateCompanyForm) as a chunk of its own: it opens only on a press of "Add a company" (AddButton), yet it was in the first load of the route that also draws Today (the route-JS budget,
 * scripts/audit-route-js.mjs). While it loads the opened panel is empty (no field, no button); if it fails to load it stays empty and nothing else breaks. AddButton puts the focus in the first field when it opens, before the chunk can
 * arrive: the form does it again once it is drawn, so the focus lands where it always did. Tests mock this module to the real component.
 */
function NoForm() {
  return null;
}
export const CreateCompanyForm = dynamic(
  () =>
    import("./create-company-form").then(
      (m) =>
        function FocusedForm(props: ComponentProps<typeof Form>) {
          useEffect(() => {
            document.getElementById("company-name")?.focus();
          }, []);
          return <m.CreateCompanyForm {...props} />;
        },
      () => NoForm,
    ),
  { ssr: false, loading: () => null },
);
