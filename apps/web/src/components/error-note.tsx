import { ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import { ApiError } from "@/lib/api";

export type Failure = { message: string; requestId: string | null };

export function toFailure(error: unknown): Failure {
  if (error instanceof ApiError) return { message: error.message, requestId: error.requestId };
  return { message: "Hani could not be reached. Check your connection and try again.", requestId: null };
}

export function ErrorNote({ failure, onRetry }: { failure: Failure; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-3 text-red-800">
      <ExclamationTriangleIcon className="mt-0.5 size-5 shrink-0" />
      <div className="min-w-0 flex-1">
        <p>{failure.message}</p>
        {failure.requestId && (
          <p className="mt-1 text-sm break-all text-red-700">Reference: {failure.requestId}</p>
        )}
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="shrink-0 font-medium underline">
          Retry
        </button>
      )}
    </div>
  );
}
