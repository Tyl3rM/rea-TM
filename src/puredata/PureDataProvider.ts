import { PURE_DATA_PROVIDER_IDENTITY } from "./PureDataProviderIdentity.js";
import {
  ArtifactResourceScope,
  artifactFixedLimitFailure,
  readStableArtifact,
  translateArtifactFailure,
} from "../resources/index.js";
import type { ExecutionOptions } from "../ports/AnalysisProvider.js";
import type { PureDataPort } from "../ports/puredata/PureDataPort.js";
import type { AnalysisError } from "../domain/analysisErrorBase.js";
import { AnalysisOutputError } from "../domain/analysisErrorCore.js";
import {
  parsePureDataPatch,
  pureDataPatchSchema,
  type PureDataPatch,
  type InspectPureDataInput,
} from "../domain/puredata/pureDataPatch.js";
import { err, ok, type Result } from "../domain/result.js";
import {
  classifyProviderFailure,
  type ProviderFailureDialect,
} from "../providers/classifyProviderFailure.js";

const OPERATION = "inspect_puredata";
const INPUT_BYTES = 64 * 1024 * 1024;
const INPUT_ALLOWANCE = {
  kind: "input",
  name: "The 64 MiB Pure Data patch input allowance",
  limit: INPUT_BYTES,
  unit: "bytes",
} as const;

const pureDataReadDialect = (path: string): ProviderFailureDialect => ({
  providerId: PURE_DATA_PROVIDER_IDENTITY.id,
  operation: OPERATION,
  file: {
    path,
    description: "Pure Data patch",
    fileSize: (_failure, details) =>
      translateArtifactFailure(
        OPERATION,
        path,
        artifactFixedLimitFailure(
          INPUT_ALLOWANCE,
          `The selected Pure Data patch exceeds the ${String(INPUT_BYTES)}-byte input allowance: ${path}`,
          "file-size",
          details,
        ),
      ),
  },
  unclassified: (cause) => translateArtifactFailure(OPERATION, path, cause),
});

/** Read a Pure Data patch's committed text without evaluating or loading it. */
export class PureDataProvider implements PureDataPort {
  readonly identity = PURE_DATA_PROVIDER_IDENTITY;
  readonly #resources = new ArtifactResourceScope();

  close(): Promise<void> {
    return this.#resources.close();
  }

  async inspect(
    input: InspectPureDataInput,
    options?: ExecutionOptions,
  ): Promise<Result<PureDataPatch, AnalysisError>> {
    try {
      const snapshot = await this.#resources.run(() =>
        readStableArtifact(
          input.path,
          INPUT_BYTES,
          options?.signal,
          undefined,
          this.#resources,
        ),
      );
      options?.signal?.throwIfAborted();
      const report = parsePureDataPatch(snapshot.bytes.toString("utf8"));
      const value = {
        ...report,
        artifact: {
          path: input.path,
          sha256: snapshot.sha256,
          bytes: snapshot.bytes.length,
        },
        format: "puredata" as const,
      };
      const validated = pureDataPatchSchema.safeParse(value);
      if (!validated.success)
        throw new AnalysisOutputError(
          OPERATION,
          "Pure Data reader produced invalid patch values.",
          { cause: validated.error },
        );
      return ok(validated.data);
    } catch (cause: unknown) {
      return err(
        classifyProviderFailure(cause, pureDataReadDialect(input.path)),
      );
    }
  }
}
