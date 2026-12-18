import type { SettingGroup } from "@/lib/staff/business-settings";

/**
 * "Settings" on the support view of a business (staff console P0 card 1, 18 Dec 2026): every setting the shop has, read-only, one small box per group (closed words, dates, masked values). A group the API did not
 * answer says "Not known" on its own. Server markup, no script; staff change nothing here (the changes that are safe have their own buttons elsewhere, with a reason and a typed word).
 */
export function BusinessSettings({ groups }: { groups: SettingGroup[] }) {
  return (
    <section className="sc-card sc-pad" aria-label="Settings" data-part="business-settings">
      <h2 className="sc-h2">Settings</h2>
      <p className="sc-note">Everything the business has set, read-only. Masked where it is personal. This look is in the Audit log.</p>
      <div className="sc-analysis" data-part="settings-groups">
        {groups.map((g) => (
          <section key={g.key} className="sc-card sc-pad" aria-label={g.title} data-group={g.key}>
            <h3 className="sc-h2">{g.title}</h3>
            {g.unknown ? (
              <p className="sc-mut" data-part="group-unknown">Not known: this part could not be read.</p>
            ) : (
              <>
                {g.rows.length > 0 ? (
                  <ul className="sc-list">
                    {g.rows.map((r) => (
                      <li key={r.label} className="sc-li">
                        <span>{r.label}</span>
                        <b>{r.value}</b>
                      </li>
                    ))}
                  </ul>
                ) : null}
                {g.lists.map((l) => (
                  <div key={l.title} data-list={l.title}>
                    <p className="sc-note">{l.title}</p>
                    {l.items.length === 0 ? (
                      <p className="sc-mut">{l.empty}</p>
                    ) : (
                      <ul className="sc-rows">
                        {l.items.map((item, i) => (
                          <li key={i}>
                            <small>{item}</small>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ))}
              </>
            )}
          </section>
        ))}
      </div>
    </section>
  );
}
