"use client";

import {
  CircleAlert,
  CircleCheck,
  FileText,
  Image as ImageIcon,
  LoaderCircle,
  RotateCw,
  Upload,
  X,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { useDropzone } from "react-dropzone";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";
import {
  ACCEPTED_TYPES,
  MAX_FILES_PER_BATCH,
  clientFileError,
  extensionOf,
  formatBytes,
} from "@/lib/documents/rules";

/** Subidas simultáneas: suficientes para aprovechar la conexión sin saturar el servidor. */
const CONCURRENCY = 3;

type ItemState = "queued" | "uploading" | "checking" | "done" | "error";

type UploadItem = {
  key: string;
  file: File;
  state: ItemState;
  progress: number;
  error?: string;
  /** Un fallo de red o del servidor se puede reintentar; un archivo inválido, no. */
  retriable?: boolean;
  duplicateOf?: { name: string; createdAt: string };
};

type ApiBody = {
  error?: { message?: string };
  duplicate_of?: { original_filename: string; created_at: string } | null;
};

const dateFormat = new Intl.DateTimeFormat("es-ES", { dateStyle: "medium" });

function sendFile(file: File, onProgress: (fraction: number) => void) {
  return new Promise<{ status: number; body: ApiBody | null }>((resolve, reject) => {
    // XMLHttpRequest (y no fetch) porque es la única API del navegador que
    // informa del progreso de subida.
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/documentos");
    xhr.responseType = "json";
    xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
    xhr.setRequestHeader("Content-Type", file.type || "application/octet-stream");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    xhr.onload = () => resolve({ status: xhr.status, body: xhr.response as ApiBody | null });
    xhr.onerror = () => reject(new Error("network"));
    xhr.send(file);
  });
}

export function Uploader() {
  const router = useRouter();
  const [items, setItems] = useState<UploadItem[]>([]);
  const counter = useRef(0);

  function patch(key: string, change: Partial<UploadItem>) {
    setItems((prev) => prev.map((item) => (item.key === key ? { ...item, ...change } : item)));
  }

  async function uploadOne(item: UploadItem): Promise<boolean> {
    patch(item.key, { state: "uploading", progress: 0, error: undefined });
    try {
      const { status, body } = await sendFile(item.file, (fraction) => {
        patch(
          item.key,
          fraction >= 1
            ? { state: "checking", progress: 100 }
            : { progress: Math.round(fraction * 100) },
        );
      });
      if (status === 201) {
        const dup = body?.duplicate_of;
        patch(item.key, {
          state: "done",
          progress: 100,
          duplicateOf: dup ? { name: dup.original_filename, createdAt: dup.created_at } : undefined,
        });
        return true;
      }
      patch(item.key, {
        state: "error",
        error: body?.error?.message ?? "No se ha podido subir el archivo.",
        retriable: status >= 500 || status === 401,
      });
    } catch {
      patch(item.key, {
        state: "error",
        error: "Se ha perdido la conexión. Comprueba tu red e inténtalo de nuevo.",
        retriable: true,
      });
    }
    return false;
  }

  /** `rejectedBefore`: archivos descartados ya en el navegador, para el resumen final. */
  async function runBatch(batch: UploadItem[], rejectedBefore = 0) {
    const queue = [...batch];
    let uploaded = 0;
    async function worker() {
      for (let next = queue.shift(); next; next = queue.shift()) {
        if (await uploadOne(next)) uploaded += 1;
      }
    }
    await Promise.all(Array.from({ length: Math.min(CONCURRENCY, queue.length) }, worker));
    if (uploaded > 0) {
      toast.success(uploaded === 1 ? "1 documento subido." : `${uploaded} documentos subidos.`);
      router.refresh(); // actualiza el historial (componente de servidor)
    }
    const failed = batch.length - uploaded + rejectedBefore;
    if (failed > 0) {
      toast.error(
        failed === 1
          ? "1 archivo no se ha podido subir."
          : `${failed} archivos no se han podido subir.`,
      );
    }
  }

  function addFiles(files: File[]) {
    if (files.length === 0) return;
    let selected = files;
    if (files.length > MAX_FILES_PER_BATCH) {
      selected = files.slice(0, MAX_FILES_PER_BATCH);
      toast.warning(
        `Puedes subir hasta ${MAX_FILES_PER_BATCH} archivos a la vez. Se han añadido los ${MAX_FILES_PER_BATCH} primeros.`,
      );
    }
    const created = selected.map((file): UploadItem => {
      counter.current += 1;
      const error = clientFileError(file);
      return error
        ? { key: `f${counter.current}`, file, state: "error", progress: 0, error }
        : { key: `f${counter.current}`, file, state: "queued", progress: 0 };
    });
    setItems((prev) => [...created, ...prev]);
    const valid = created.filter((item) => item.state === "queued");
    void runBatch(valid, created.length - valid.length);
  }

  const { getRootProps, getInputProps, isDragActive, open, inputRef } = useDropzone({
    // Se aceptan todos los archivos para explicar por qué se rechaza cada uno;
    // `accept` solo filtra el selector de archivos del sistema.
    onDrop: (accepted, rejected) => {
      addFiles([...accepted, ...rejected.map((r) => r.file)]);
      // Sin esto, volver a elegir el mismo archivo no dispara ningún evento.
      if (inputRef.current) inputRef.current.value = "";
    },
    accept: Object.fromEntries(Object.entries(ACCEPTED_TYPES).map(([k, v]) => [k, [...v]])),
    noClick: true,
    noKeyboard: true,
    multiple: true,
  });

  const busy = items.some(
    (i) => i.state === "queued" || i.state === "uploading" || i.state === "checking",
  );
  const doneCount = items.filter((i) => i.state === "done").length;

  return (
    <div className="grid gap-4">
      <div
        {...getRootProps({
          className: cn(
            "grid place-items-center gap-3 rounded-xl border-2 border-dashed px-6 py-12 text-center transition-colors",
            isDragActive ? "border-primary bg-primary/5" : "border-border bg-card",
          ),
        })}
      >
        <input {...getInputProps({ "aria-label": "Seleccionar facturas" })} />
        <span className="grid size-11 place-items-center rounded-full bg-accent text-accent-foreground">
          <Upload className="size-5" aria-hidden="true" />
        </span>
        <div>
          <p className="font-medium">
            {isDragActive ? "Suelta los archivos para subirlos" : "Arrastra aquí tus facturas"}
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            PDF, JPG o PNG · hasta 15 MB por archivo · {MAX_FILES_PER_BATCH} archivos a la vez
          </p>
        </div>
        <Button type="button" variant="outline" onClick={open}>
          Seleccionar archivos
        </Button>
      </div>

      {items.length > 0 ? (
        <section aria-labelledby="titulo-subidas" className="rounded-xl border bg-card">
          <div className="flex items-center justify-between gap-2 border-b px-4 py-2.5">
            <h2 id="titulo-subidas" className="text-sm font-medium">
              Esta sesión
            </h2>
            <p className="text-xs text-muted-foreground" aria-live="polite">
              {doneCount} de {items.length} subidos
            </p>
          </div>
          <ul className="divide-y">
            {items.map((item) => (
              <UploadRow
                key={item.key}
                item={item}
                onRetry={() => void runBatch([item])}
                onRemove={() => setItems((prev) => prev.filter((i) => i.key !== item.key))}
              />
            ))}
          </ul>
          {!busy ? (
            <div className="border-t px-4 py-2.5 text-right">
              <Button variant="ghost" size="sm" onClick={() => setItems([])}>
                Limpiar lista
              </Button>
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}

function UploadRow({
  item,
  onRetry,
  onRemove,
}: {
  item: UploadItem;
  onRetry: () => void;
  onRemove: () => void;
}) {
  const isImage = [".jpg", ".jpeg", ".png"].includes(extensionOf(item.file.name));
  const Icon = isImage ? ImageIcon : FileText;
  return (
    <li className="flex items-start gap-3 px-4 py-3" data-state={item.state}>
      <Icon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
      <div className="grid min-w-0 flex-1 gap-1.5">
        <div className="flex items-baseline justify-between gap-3">
          <p className="truncate text-sm font-medium">{item.file.name}</p>
          <span className="shrink-0 text-xs text-muted-foreground">
            {formatBytes(item.file.size)}
          </span>
        </div>
        <RowStatus item={item} />
      </div>
      {item.state === "error" && item.retriable ? (
        <Button
          variant="ghost"
          size="icon"
          className="size-7"
          onClick={onRetry}
          aria-label={`Reintentar ${item.file.name}`}
        >
          <RotateCw aria-hidden="true" />
        </Button>
      ) : null}
      {item.state === "done" || item.state === "error" ? (
        <Button
          variant="ghost"
          size="icon"
          className="size-7"
          onClick={onRemove}
          aria-label={`Quitar ${item.file.name} de la lista`}
        >
          <X aria-hidden="true" />
        </Button>
      ) : null}
    </li>
  );
}

function RowStatus({ item }: { item: UploadItem }) {
  switch (item.state) {
    case "queued":
      return <p className="text-xs text-muted-foreground">En espera…</p>;
    case "uploading":
      return (
        <div className="flex items-center gap-3">
          <Progress
            value={item.progress}
            className="h-1.5"
            aria-label={`Progreso de ${item.file.name}`}
          />
          <span className="w-9 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
            {item.progress} %
          </span>
        </div>
      );
    case "checking":
      return (
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" />
          Comprobando el archivo…
        </p>
      );
    case "done":
      return (
        <div className="grid gap-1">
          <p className="flex items-center gap-1.5 text-xs text-success">
            <CircleCheck className="size-3.5" aria-hidden="true" />
            Subido
          </p>
          {item.duplicateOf ? (
            <p className="flex items-start gap-1.5 text-xs text-foreground">
              <CircleAlert className="mt-px size-3.5 shrink-0 text-warning" aria-hidden="true" />
              Ya habías subido este mismo archivo («{item.duplicateOf.name}», el{" "}
              {dateFormat.format(new Date(item.duplicateOf.createdAt))}). Si es un error, elimínalo
              del historial.
            </p>
          ) : null}
        </div>
      );
    case "error":
      return (
        <p className="flex items-start gap-1.5 text-xs text-destructive" role="alert">
          <CircleAlert className="mt-px size-3.5 shrink-0" aria-hidden="true" />
          {item.error}
        </p>
      );
  }
}
