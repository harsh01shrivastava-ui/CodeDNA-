import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useMemo, useState } from "react";
import type { ReactNode } from "react";

export interface DataTableColumn<T> {
  key: string;
  header: string;
  align?: "left" | "right" | "center";
  className?: string;
  sortValue?: (row: T) => string | number | boolean | null | undefined;
  render: (row: T) => ReactNode;
}

export interface DataTableProps<T> {
  rows: T[];
  columns: DataTableColumn<T>[];
  getRowKey: (row: T, index: number) => string;
  searchPlaceholder?: string;
  searchFilter?: (row: T, query: string) => boolean;
  pageSize?: number;
  initialSortKey?: string;
  initialSortDirection?: "asc" | "desc";
  emptyMessage?: string;
  onRowClick?: (row: T) => void;
  toolbarExtra?: ReactNode;
}

/**
 * Reusable typed table with search, column sorting, and client-side pagination.
 */
export function DataTable<T>({
  rows,
  columns,
  getRowKey,
  searchPlaceholder = "Filter rows…",
  searchFilter,
  pageSize = 15,
  initialSortKey,
  initialSortDirection = "desc",
  emptyMessage = "No matching records found.",
  onRowClick,
  toolbarExtra,
}: DataTableProps<T>) {
  const [query, setQuery] = useState("");
  const [sortKey, setSortKey] = useState<string | null>(initialSortKey ?? null);
  const [sortDirection, setSortDirection] = useState<"asc" | "desc">(
    initialSortDirection,
  );
  const [page, setPage] = useState(0);

  const filteredRows = useMemo(() => {
    const trimmed = query.trim().toLowerCase();
    if (!trimmed || !searchFilter) {
      return rows;
    }
    return rows.filter((row) => searchFilter(row, trimmed));
  }, [rows, query, searchFilter]);

  const sortedRows = useMemo(() => {
    if (!sortKey) {
      return filteredRows;
    }
    const column = columns.find((col) => col.key === sortKey);
    if (!column?.sortValue) {
      return filteredRows;
    }
    const getter = column.sortValue;
    return [...filteredRows].sort((a, b) => {
      const valA = getter(a);
      const valB = getter(b);
      if (valA === valB) return 0;
      if (valA === null || valA === undefined) return 1;
      if (valB === null || valB === undefined) return -1;

      let cmp = 0;
      if (typeof valA === "number" && typeof valB === "number") {
        cmp = valA - valB;
      } else if (typeof valA === "boolean" && typeof valB === "boolean") {
        cmp = Number(valA) - Number(valB);
      } else {
        cmp = String(valA).localeCompare(String(valB));
      }
      return sortDirection === "asc" ? cmp : -cmp;
    });
  }, [filteredRows, columns, sortKey, sortDirection]);

  const totalPages = Math.max(1, Math.ceil(sortedRows.length / pageSize));
  const safePage = Math.min(page, totalPages - 1);
  const pageStart = safePage * pageSize;
  const visibleRows = sortedRows.slice(pageStart, pageStart + pageSize);

  const handleSort = (column: DataTableColumn<T>) => {
    if (!column.sortValue) return;
    if (sortKey === column.key) {
      setSortDirection((prev) => (prev === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(column.key);
      setSortDirection("desc");
    }
    setPage(0);
  };

  const alignClass = (align?: "left" | "right" | "center") =>
    align === "right"
      ? "text-right"
      : align === "center"
        ? "text-center"
        : "text-left";

  return (
    <div className="flex flex-col">
      {(searchFilter || toolbarExtra) && (
        <div
          className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          {searchFilter ? (
            <div className="relative w-full max-w-xs">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2"
                style={{ color: "var(--text-muted)" }}
              />
              <input
                type="search"
                value={query}
                onChange={(event) => {
                  setQuery(event.target.value);
                  setPage(0);
                }}
                placeholder={searchPlaceholder}
                className="w-full rounded-lg border py-1.5 pl-8 pr-3 text-xs outline-none transition-colors focus:border-blue-500"
                style={{
                  backgroundColor: "var(--surface-canvas)",
                  borderColor: "var(--border-subtle)",
                  color: "var(--text-primary)",
                }}
              />
            </div>
          ) : (
            <div />
          )}
          <div className="flex flex-wrap items-center gap-2">
            {toolbarExtra}
            <span
              className="font-mono text-[11px]"
              style={{ color: "var(--text-muted)" }}
            >
              {sortedRows.length} item{sortedRows.length === 1 ? "" : "s"}
            </span>
          </div>
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr
              className="border-b"
              style={{
                backgroundColor: "var(--surface-muted)",
                borderColor: "var(--border-subtle)",
              }}
            >
              {columns.map((column) => {
                const isSortable = Boolean(column.sortValue);
                const isActive = sortKey === column.key;

                return (
                  <th
                    key={column.key}
                    scope="col"
                    className={`px-4 py-2.5 font-medium whitespace-nowrap ${alignClass(column.align)} ${column.className ?? ""}`}
                    style={{ color: "var(--text-secondary)" }}
                  >
                    {isSortable ? (
                      <button
                        type="button"
                        onClick={() => handleSort(column)}
                        className={`inline-flex items-center gap-1 transition-opacity hover:opacity-100 ${isActive ? "opacity-100" : "opacity-80"}`}
                      >
                        <span>{column.header}</span>
                        {isActive ? (
                          sortDirection === "asc" ? (
                            <ArrowUp className="h-3 w-3" />
                          ) : (
                            <ArrowDown className="h-3 w-3" />
                          )
                        ) : (
                          <ArrowUpDown className="h-3 w-3 opacity-50" />
                        )}
                      </button>
                    ) : (
                      column.header
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {visibleRows.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="px-4 py-10 text-center text-sm"
                  style={{ color: "var(--text-muted)" }}
                >
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              visibleRows.map((row, index) => (
                <tr
                  key={getRowKey(row, pageStart + index)}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  className={`border-b last:border-b-0 transition-colors ${
                    onRowClick
                      ? "cursor-pointer hover:bg-blue-500/5"
                      : "hover:bg-slate-500/5"
                  }`}
                  style={{ borderColor: "var(--border-subtle)" }}
                >
                  {columns.map((column) => (
                    <td
                      key={column.key}
                      className={`px-4 py-2.5 ${alignClass(column.align)} ${column.className ?? ""}`}
                      style={{ color: "var(--text-primary)" }}
                    >
                      {column.render(row)}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {totalPages > 1 && (
        <div
          className="flex items-center justify-between border-t px-4 py-2.5 text-xs"
          style={{
            borderColor: "var(--border-subtle)",
            color: "var(--text-muted)",
          }}
        >
          <span>
            Showing {pageStart + 1}–
            {Math.min(pageStart + pageSize, sortedRows.length)} of{" "}
            {sortedRows.length}
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={safePage === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              className="inline-flex items-center rounded-md border p-1 transition-opacity disabled:opacity-40"
              style={{
                borderColor: "var(--border-subtle)",
                color: "var(--text-primary)",
              }}
              aria-label="Previous page"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <span className="px-1 font-mono">
              {safePage + 1}/{totalPages}
            </span>
            <button
              type="button"
              disabled={safePage >= totalPages - 1}
              onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
              className="inline-flex items-center rounded-md border p-1 transition-opacity disabled:opacity-40"
              style={{
                borderColor: "var(--border-subtle)",
                color: "var(--text-primary)",
              }}
              aria-label="Next page"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
