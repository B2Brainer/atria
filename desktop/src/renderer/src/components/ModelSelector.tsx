import { useMemo, useState } from "react";

import { IconChevronDown } from "./icons";
import type { ModelDescriptor } from "../../../shared/types";

interface Props {
  models: ModelDescriptor[];
  providerId: string;
  modelId: string;
  onSelect(providerId: string, modelId: string): void;
}

function capitalize(value: string): string {
  return value.length === 0 ? value : value[0].toUpperCase() + value.slice(1);
}

// Grouping/filtering/selection-marking is driven entirely by the `models`
// prop: adding a provider or model to the catalog never requires a change
// here, only to the data passed in (Constraints: catalog extensibility).
export default function ModelSelector({ models, providerId, modelId, onSelect }: Props) {
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState("");

  const selected = models.find(
    (model) => model.provider_id === providerId && model.model_id === modelId,
  );

  const groups = useMemo(() => {
    const term = filter.trim().toLowerCase();
    const matches = term
      ? models.filter(
          (model) =>
            model.display_name.toLowerCase().includes(term) ||
            model.provider_id.toLowerCase().includes(term) ||
            model.model_id.toLowerCase().includes(term),
        )
      : models;

    const grouped: Record<string, ModelDescriptor[]> = {};
    for (const model of matches) {
      (grouped[model.provider_id] ??= []).push(model);
    }
    return grouped;
  }, [models, filter]);

  const closePopover = () => {
    setOpen(false);
    setFilter("");
  };

  return (
    <div className="model-selector">
      <button
        type="button"
        className="model-selector-trigger btn"
        onClick={() => setOpen((value) => !value)}
        disabled={models.length === 0}
      >
        {selected ? `${capitalize(selected.provider_id)} / ${selected.display_name}` : "Loading models…"}
        <IconChevronDown />
      </button>
      {open && (
        <div className="model-selector-popover">
          <input
            type="text"
            className="model-selector-filter"
            placeholder="Search models..."
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Escape") closePopover();
            }}
            autoFocus
          />
          <div className="model-selector-list" role="listbox">
            {Object.entries(groups).map(([groupProviderId, groupModels]) => (
              <div key={groupProviderId}>
                <div className="history-group-label">{groupProviderId.toUpperCase()}</div>
                {groupModels.map((model) => {
                  const isSelected =
                    model.provider_id === providerId && model.model_id === modelId;
                  const choose = () => {
                    onSelect(model.provider_id, model.model_id);
                    closePopover();
                  };
                  return (
                    <div
                      key={`${model.provider_id}:${model.model_id}`}
                      className={`model-selector-row${isSelected ? " selected" : ""}`}
                      role="option"
                      aria-selected={isSelected}
                      tabIndex={0}
                      onClick={choose}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          choose();
                        } else if (event.key === "Escape") {
                          closePopover();
                        }
                      }}
                    >
                      {model.display_name}
                    </div>
                  );
                })}
              </div>
            ))}
            {Object.keys(groups).length === 0 && (
              <div className="model-selector-empty">No models match.</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
