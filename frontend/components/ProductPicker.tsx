"use client";

import { useEffect } from "react";
import { Select, Skeleton } from "@/components/ui";
import { useApi } from "@/hooks/useApi";
import type { Product } from "@/types";

export function useProducts() {
  return useApi<{ items: Product[]; total: number }>("/products?page_size=200");
}

export function ProductPicker({ value, onChange, products, id = "product" }: { value: number | null; onChange: (id: number) => void; products: Product[] | undefined; id?: string }) {
  useEffect(() => {
    if (products?.length && value === null) onChange(products[0].id);
  }, [products, value, onChange]);
  if (!products) return <Skeleton className="h-9 w-full" />;
  return (
    <Select id={id} value={value ?? ""} onChange={(e) => onChange(Number(e.target.value))} aria-label="Product">
      {products.map((p) => (
        <option key={p.id} value={p.id}>
          {p.sku} — {(p.description || "").slice(0, 40)} ({p.demand_class})
        </option>
      ))}
    </Select>
  );
}
