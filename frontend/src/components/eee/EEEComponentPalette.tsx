import React, { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, Plus, Search } from "lucide-react";
import { EEECatalogItem } from "../../types/api";

interface EEEComponentPaletteProps {
  categories: Array<{ id: string; name: string }>;
  items: EEECatalogItem[];
  onQuickAdd: (item: EEECatalogItem) => void;
}

const SUPPORT_BADGE: Record<string, { label: string; cls: string }> = {
  full_spice_mna: { label: "MNA", cls: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300" },
  mixed_signal_behavioral: { label: "Mixed", cls: "bg-sky-500/15 text-sky-700 dark:text-sky-300" },
  mathematical_macromodel: { label: "Macro", cls: "bg-violet-500/15 text-violet-700 dark:text-violet-300" },
  educational_approximation: { label: "Edu", cls: "bg-amber-500/15 text-amber-700 dark:text-amber-300" },
};

export const EEEComponentPalette: React.FC<EEEComponentPaletteProps> = ({
  categories,
  items,
  onQuickAdd,
}) => {
  const [search, setSearch] = useState("");
  const [openCats, setOpenCats] = useState<Record<string, boolean>>({
    A: true,
    B: true,
    C: true,
    D: false,
    E: false,
    F: false,
    G: false,
    H: true,
  });

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (i) =>
        i.name.toLowerCase().includes(q) ||
        i.type.toLowerCase().includes(q) ||
        i.description.toLowerCase().includes(q)
    );
  }, [items, search]);

  const toggleCat = (id: string) => {
    setOpenCats((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const handleDragStart = (event: React.DragEvent, item: EEECatalogItem) => {
    event.dataTransfer.setData(
      "application/eee-lab-component",
      JSON.stringify(item)
    );
    event.dataTransfer.effectAllowed = "move";
  };

  return (
    <aside className="glass-panel flex h-[580px] flex-col rounded-3xl p-3.5">
      <div className="mb-2.5">
        <div className="text-xs font-bold uppercase tracking-wider text-[var(--text-secondary)]">
          Component Library ({items.length})
        </div>
        <div className="relative mt-2">
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[var(--text-muted)]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search resistor, diode, buck..."
            className="pearl-input w-full py-1.5 pl-8 pr-2.5 text-xs placeholder:text-[var(--text-muted)]"
          />
        </div>
      </div>

      <div className="flex-1 space-y-2 overflow-y-auto pr-1">
        {categories.map((cat) => {
          const catItems = filtered.filter((i) => i.category === cat.id);
          if (catItems.length === 0) return null;
          const isOpen = search.trim() ? true : Boolean(openCats[cat.id]);

          return (
            <div
              key={cat.id}
              className="rounded-2xl border border-[var(--border-glass)] bg-[var(--bg-subtle)]/70"
            >
              <button
                type="button"
                onClick={() => toggleCat(cat.id)}
                className="flex w-full items-center justify-between px-3 py-2 text-left text-[11px] font-bold text-[var(--text-primary)] hover:text-sky-700 dark:hover:text-[#B8E8F2]"
              >
                <span className="truncate">
                  {cat.id}. {cat.name} ({catItems.length})
                </span>
                {isOpen ? (
                  <ChevronDown className="h-3.5 w-3.5 shrink-0" />
                ) : (
                  <ChevronRight className="h-3.5 w-3.5 shrink-0" />
                )}
              </button>

              {isOpen && (
                <div className="space-y-1 border-t border-[var(--border-glass)] p-1.5">
                  {catItems.map((item) => {
                    const b = SUPPORT_BADGE[item.support_level] || SUPPORT_BADGE.full_spice_mna;
                    return (
                      <button
                        key={item.type}
                        type="button"
                        draggable
                        onDragStart={(e) => handleDragStart(e, item)}
                        onClick={() => onQuickAdd(item)}
                        title={`${item.description} (${item.model_notes})`}
                        className="group flex w-full items-center justify-between gap-2 rounded-xl border border-transparent bg-[var(--surface-glass-strong)] px-2.5 py-1.5 text-left transition hover:border-[#83B8D1]"
                      >
                        <div className="min-w-0">
                          <div className="truncate text-[11px] font-semibold text-[var(--text-primary)] group-hover:text-sky-700 dark:group-hover:text-[#B8E8F2]">
                            {item.name}
                          </div>
                          <div className="truncate text-[9px] text-[var(--text-muted)]">
                            {item.pins.length} pins
                          </div>
                        </div>
                        <div className="flex shrink-0 items-center gap-1">
                          <span className={`rounded-md px-1.5 py-0.5 text-[9px] font-semibold ${b.cls}`}>
                            {b.label}
                          </span>
                          <Plus className="h-3 w-3 text-[var(--text-muted)] group-hover:text-sky-600 dark:group-hover:text-[#B8E8F2]" />
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </aside>
  );
};
