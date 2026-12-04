import { describe, expect, it, vi } from 'vitest';

import { LinkFormat } from '@ci-dokumentor/core';
import { GenerateDocumentationUseCase } from './generate-documentation.usecase.js';

const input = {
  outputFormat: 'text',
  source: './action.yml',
  dryRun: false,
  sections: {},
  formatterOptions: { linkFormat: LinkFormat.Auto },
};

function makeUseCase(resources: Record<string, string[]>) {
  const logger = {
    info: vi.fn(),
    result: vi.fn(),
  };
  const reader = {
    findResources: vi.fn(async (pattern: string) => resources[pattern] ?? []),
    resourceExists: vi.fn(() => true),
  };
  const provider = {
    getPlatformName: vi.fn(() => 'github'),
    getOptions: vi.fn(() => ({})),
    setOptions: vi.fn(),
  };
  const repositoryService = {
    autoDetectRepositoryProvider: vi.fn(async () => provider),
  };
  const adapter = {
    getPlatformName: vi.fn(() => 'github-actions'),
  };
  const generatorService = {
    autoDetectCicdAdapter: vi.fn(() => adapter),
    generateDocumentationForPlatform: vi.fn(async ({ source }: { source: string }) => ({
      destination: `docs/${source.replace('./', '')}.md`,
      data: `generated:${source}`,
    })),
  };
  const concurrencyService = {
    executeWithLimit: vi.fn(async (tasks: Array<() => Promise<unknown>>) =>
      Promise.allSettled(tasks.map((task) => task())),
    ),
  };

  const useCase = new GenerateDocumentationUseCase(
    logger as never,
    generatorService as never,
    repositoryService as never,
    reader as never,
    concurrencyService as never,
  );

  return {
    useCase,
    logger,
    reader,
    generatorService,
    concurrencyService,
  };
}

describe('GenerateDocumentationUseCase public execution behavior', () => {
  it('generates documentation for one resolved source', async () => {
    const { useCase, generatorService, logger } = makeUseCase({
      './action.yml': ['./action.yml'],
    });

    const result = await useCase.execute(input);

    expect(result).toEqual({
      success: true,
      destination: 'docs/action.yml.md',
      data: 'generated:./action.yml',
    });
    expect(generatorService.generateDocumentationForPlatform).toHaveBeenCalledWith(
      expect.objectContaining({ source: './action.yml', dryRun: false }),
    );
    expect(logger.result).toHaveBeenCalledWith(result, 'text');
  });

  it('deduplicates, sorts, and processes multiple resolved sources', async () => {
    const { useCase, generatorService, concurrencyService } = makeUseCase({
      '*.yml': ['./b.yml', './a.yml', './a.yml'],
    });

    const result = await useCase.execute({ ...input, source: '*.yml' });

    expect(result).toEqual({
      success: true,
      results: [
        { source: './a.yml', success: true, destination: 'docs/a.yml.md' },
        { source: './b.yml', success: true, destination: 'docs/b.yml.md' },
      ],
    });
    expect(
      generatorService.generateDocumentationForPlatform.mock.calls.map(
        ([options]) => options.source,
      ),
    ).toEqual(['./a.yml', './b.yml']);
    expect(concurrencyService.executeWithLimit).toHaveBeenCalledWith(
      expect.any(Array),
      5,
    );
  });

  it('reports the source when one item in a multi-file run fails', async () => {
    const { useCase, generatorService } = makeUseCase({
      '*.yml': ['./a.yml', './b.yml'],
    });
    generatorService.generateDocumentationForPlatform.mockImplementation(
      async ({ source }: { source: string }) => {
        if (source === './b.yml') throw new Error('cannot generate');
        return {
          destination: 'docs/a.yml.md',
          data: 'generated:./a.yml',
        };
      },
    );

    await expect(
      useCase.execute({ ...input, source: '*.yml' }),
    ).rejects.toThrow(
      'Failed to process 1 of 2 files:\n  - ./b.yml: cannot generate',
    );
  });
});
