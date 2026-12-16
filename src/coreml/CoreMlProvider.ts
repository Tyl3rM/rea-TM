import { CORE_ML_PROVIDER_IDENTITY } from "./CoreMlProviderIdentity.js";
import { stat } from "node:fs/promises";
import { isAbsolute, join } from "node:path";

import {
  ArtifactResourceScope,
  artifactFixedLimitFailure,
  readStableArtifact,
  translateArtifactFailure,
} from "../resources/index.js";
import type { ExecutionOptions } from "../ports/AnalysisProvider.js";
import type { CoreMlPort } from "../ports/coreml/CoreMlPort.js";
import type { AnalysisError } from "../domain/analysisErrorBase.js";
import {
  AnalysisInputError,
  AnalysisOutputError,
} from "../domain/analysisErrorCore.js";
import {
  coreMlModelSchema,
  projectCoreMlMetadata,
  type CoreMlModel,
  type InspectCoreMlModelInput,
} from "../domain/coreml/coreMlModel.js";
import { err, ok, type Result } from "../domain/result.js";
import {
  classifyProviderFailure,
  type ProviderFailureDialect,
} from "../providers/classifyProviderFailure.js";

const OPERATION = "inspect_coreml_model";
const METADATA_BYTES = 32 * 1024 * 1024;
const INPUT_ALLOWANCE = {
  kind: "input",
  name: "The 32 MiB Core ML metadata.json input allowance",
  limit: METADATA_BYTES,
  unit: "bytes",
} as const;

const exists = async (path: string): Promise<boolean> => {
  try {
    await stat(path);
    return true;
  } catch {
    return false;
  }
};

const coreMlReadDialect = (path: string): ProviderFailureDialect => ({
  providerId: CORE_ML_PROVIDER_IDENTITY.id,
  operation: OPERATION,
  file: {
    path,
    description: "Core ML metadata.json",
    fileSize: (_failure, details) =>
      translateArtifactFailure(
        OPERATION,
        path,
        artifactFixedLimitFailure(
          INPUT_ALLOWANCE,
          `metadata.json in ${path} exceeds the ${String(METADATA_BYTES)}-byte Core ML metadata input allowance`,
          "file-size",
          details,
        ),
      ),
  },
  unclassified: (cause) =>
    cause instanceof SyntaxError
      ? new AnalysisInputError(OPERATION, { cause }, [
          {
            path: ["path"],
            reason: "invalid_format",
            message: `metadata.json in ${path} is not valid JSON.`,
          },
        ])
      : translateArtifactFailure(OPERATION, path, cause),
});

/** Read a compiled model's declared metadata without loading or running it. */
export class CoreMlProvider implements CoreMlPort {
  readonly identity = CORE_ML_PROVIDER_IDENTITY;
  readonly #resources = new ArtifactResourceScope();

  close(): Promise<void> {
    return this.#resources.close();
  }

  async inspect(
    input: InspectCoreMlModelInput,
    options?: ExecutionOptions,
  ): Promise<Result<CoreMlModel, AnalysisError>> {
    const directory = input.path;
    try {
      if (!isAbsolute(directory))
        throw new AnalysisInputError(OPERATION, undefined, [
          {
            path: ["path"],
            reason: "invalid_format",
            message: "Expected an absolute filesystem path on this host.",
          },
        ]);
      const metadataPath = join(directory, "metadata.json");
      const snapshot = await this.#resources.run(() =>
        readStableArtifact(
          metadataPath,
          METADATA_BYTES,
          options?.signal,
          undefined,
          this.#resources,
        ),
      );
      options?.signal?.throwIfAborted();
      const parsed: unknown = JSON.parse(snapshot.bytes.toString("utf8"));
      const report = projectCoreMlMetadata(parsed);
      const [hasMlProgram, hasWeights] = await Promise.all([
        exists(join(directory, "model.mil")),
        exists(join(directory, "weights")),
      ]);
      options?.signal?.throwIfAborted();
      const value = {
        ...report,
        artifact: {
          path: directory,
          metadata_sha256: snapshot.sha256,
          metadata_bytes: snapshot.bytes.length,
          has_ml_program: hasMlProgram,
          has_weights: hasWeights,
        },
        format: "mlmodelc" as const,
      };
      const validated = coreMlModelSchema.safeParse(value);
      if (!validated.success)
        throw new AnalysisOutputError(
          OPERATION,
          "Core ML reader produced invalid metadata values.",
          { cause: validated.error },
        );
      return ok(validated.data);
    } catch (cause: unknown) {
      return err(classifyProviderFailure(cause, coreMlReadDialect(directory)));
    }
  }
}
