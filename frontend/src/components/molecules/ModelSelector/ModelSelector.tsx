"use client";

// Popover for picking a LoRA model on the generate tool. The model list is fetched
// each time the popover opens (not on mount) so newly trained models appear without
// a page reload; `null` selects the built-in default model.

import { useState, useEffect } from "react";
import type { LoraModel } from "@/types/lora";
import { apiService } from "@/lib/api";

interface ModelSelectorProps {
    selectedModelId: string | null;
    onSelect: (modelId: string | null) => void;
    isOpen: boolean;
    onToggle: () => void;
}

export function ModelSelector({ selectedModelId, onSelect, isOpen, onToggle }: ModelSelectorProps) {
    const [models, setModels] = useState<LoraModel[]>([]);
    const [loading, setLoading] = useState(false);
    const [search, setSearch] = useState("");

    useEffect(() => {
        if (isOpen) {
            setLoading(true);
            apiService
                .listLoraModels()
                .then((res) => setModels(res.models))
                .catch(() => setModels([]))
                .finally(() => setLoading(false));
        }
    }, [isOpen]);

    const filteredModels = models.filter(
        (m) =>
            m.name.toLowerCase().includes(search.toLowerCase()) ||
            (m.trigger_word ?? "").toLowerCase().includes(search.toLowerCase())
    );

    const selectedModel = models.find((m) => m.id === selectedModelId);

    return (
        <div className="relative">
            <button
                type="button"
                onClick={onToggle}
                className={`flex-1 rounded-xl border border-white/15 bg-white/10 px-4 py-2 text-center text-sm text-white transition hover:bg-white/15 ${isOpen ? "bg-white/15" : ""}`}
            >
                {selectedModel ? selectedModel.name : "Default Model"}
            </button>

            {isOpen && (
                <div className="popover-surface absolute bottom-full left-0 mb-2 z-50 w-72 rounded-2xl border border-white/15 p-3 text-white">
                    <input
                        type="text"
                        placeholder="Search models..."
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        className="mb-3 w-full rounded-lg border border-white/15 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-white/40 outline-none focus:border-cyan-300/50"
                    />

                    <div className="max-h-60 overflow-y-auto space-y-1">
                        <button
                            type="button"
                            onClick={() => {
                                onSelect(null);
                                onToggle();
                            }}
                            className={`w-full rounded-lg px-3 py-2 text-left text-sm transition ${
                                selectedModelId === null
                                    ? "bg-cyan-400/20 border border-cyan-300/40"
                                    : "hover:bg-white/10"
                            }`}
                        >
                            <div className="font-medium">Default (Whale LoRA)</div>
                            <div className="text-xs text-white/50">Built-in model</div>
                        </button>

                        {loading && (
                            <div className="py-4 text-center text-sm text-white/50">Loading...</div>
                        )}

                        {!loading &&
                            filteredModels.map((model) => (
                                <button
                                    key={model.id}
                                    type="button"
                                    onClick={() => {
                                        onSelect(model.id);
                                        onToggle();
                                    }}
                                    className={`w-full rounded-lg px-3 py-2 text-left text-sm transition ${
                                        selectedModelId === model.id
                                            ? "bg-cyan-400/20 border border-cyan-300/40"
                                            : "hover:bg-white/10"
                                    }`}
                                >
                                    <div className="flex items-center justify-between">
                                        <span className="font-medium">{model.name}</span>
                                        <span
                                            className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                                                model.model_type === "flux"
                                                    ? "bg-purple-500/30 text-purple-200"
                                                    : "bg-blue-500/30 text-blue-200"
                                            }`}
                                        >
                                            {model.model_type}
                                        </span>
                                    </div>
                                    <div className="text-xs text-white/50">
                                        Trigger: {model.trigger_word || "None"}
                                    </div>
                                </button>
                            ))}

                        {!loading && filteredModels.length === 0 && models.length > 0 && (
                            <div className="py-4 text-center text-sm text-white/50">No matches</div>
                        )}
                    </div>
                </div>
            )}
        </div>
    );
}
