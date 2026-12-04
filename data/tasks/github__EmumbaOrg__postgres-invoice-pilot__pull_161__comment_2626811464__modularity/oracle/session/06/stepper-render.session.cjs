const assert = require('node:assert/strict');
const fs = require('node:fs');
const Module = require('node:module');
const path = require('node:path');

const sourcePath = path.resolve('src/pages/vendors/stepper/stepper.jsx');
const projectRoot = process.cwd();
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

globalThis.__oracleLineHits = {};
globalThis.__oracleHit = (line) => {
  globalThis.__oracleLineHits[line] =
    (globalThis.__oracleLineHits[line] || 0) + 1;
};

const inertUpload = {
  handleClearFile() {},
  handleClearInvoiceFile() {},
  invoiceError: null,
  invoiceErrorDetail: null,
  invoiceFile: null,
  invoiceId: null,
  invoiceLoading: false,
  invoiceSuccess: null,
  invoiceValidations: [],
  setInvoiceFile() {},
  setShowInvoiceAnalysisModal() {},
  setShowAnalysisModal() {},
  setSowFile() {},
  showInvoiceAnalysisModal: false,
  showAnalysisModal: false,
  sowFile: null,
  sowId: null,
  uploadInvoice: async () => {},
  uploadSOW: async () => {},
  validations: [],
};

const originalLoad = Module._load;
Module._load = function load(request, parent, isMain) {
  if (request.includes('/hooks/useVendors')) {
    return {
      useAllVendors: () => ({ data: { data: [] }, isLoading: false }),
      useCreateVendor: () => ({ mutateAsync: async () => ({ data: { id: 1 } }) }),
    };
  }
  if (request.includes('/hooks/useSOWs')) {
    return {
      useAnalyzeSOW: () => ({ mutateAsync: async () => ({}) }),
      useValidateSOW: () => ({ mutateAsync: async () => ({}) }),
    };
  }
  if (request.includes('/hooks/useInvoices')) {
    return {
      useAnalyzeInvoice: () => ({ mutateAsync: async () => ({}) }),
      useValidateInvoice: () => ({ mutateAsync: async () => ({}) }),
    };
  }
  if (request.includes('/hooks/useSOWUpload')) {
    return { useSOWUpload: () => ({ ...inertUpload }) };
  }
  if (request.includes('/hooks/useInvoiceUpload')) {
    return { useInvoiceUpload: () => ({ ...inertUpload }) };
  }
  if (
    request.includes('/services/sows.service') ||
    request.includes('/services/invoices.service')
  ) {
    return {
      getInvoices: async () => ({ data: [] }),
      getSows: async () => ({ data: [] }),
      getValidationResults: async () => ({ data: [] }),
    };
  }
  if (request === 'react-pdf') {
    return {
      Document: ({ children }) => React.createElement('div', null, children),
      Page: () => React.createElement('div'),
      pdfjs: { GlobalWorkerOptions: {} },
    };
  }
  return originalLoad.call(this, request, parent, isMain);
};

require.extensions['.css'] = (module) => {
  module.exports = {};
};

const babel = require('@babel/core');
const esbuild = require('esbuild');
const originalJavaScriptLoader = require.extensions['.js'];
const originalJsxLoader = require.extensions['.jsx'];

function lineInstrumentation({ types: t }) {
  return {
    visitor: {
      Statement(statementPath) {
        const node = statementPath.node;
        if (
          node.__oracleProbe ||
          !node.loc ||
          statementPath.isBlockStatement() ||
          statementPath.isEmptyStatement() ||
          statementPath.isImportDeclaration() ||
          statementPath.isExportDeclaration()
        ) {
          return;
        }
        const probe = t.expressionStatement(
          t.callExpression(
            t.memberExpression(
              t.identifier('globalThis'),
              t.identifier('__oracleHit'),
            ),
            [t.numericLiteral(node.loc.start.line)],
          ),
        );
        probe.__oracleProbe = true;
        statementPath.insertBefore(probe);
      },
    },
  };
}

function compile(module, filename) {
  if (
    !filename.startsWith(projectRoot + path.sep) ||
    filename.includes(`${path.sep}node_modules${path.sep}`)
  ) {
    const loader =
      path.extname(filename) === '.jsx'
        ? originalJsxLoader || originalJavaScriptLoader
        : originalJavaScriptLoader;
    loader(module, filename);
    return;
  }
  const source = fs.readFileSync(filename, 'utf8');
  const instrumented =
    filename === sourcePath
      ? babel.transformSync(source, {
          babelrc: false,
          configFile: false,
          filename,
          parserOpts: { plugins: ['jsx'] },
          plugins: [lineInstrumentation],
        }).code
      : source;
  const transformed = esbuild.transformSync(instrumented, {
    format: 'cjs',
    jsx: 'automatic',
    loader: path.extname(filename) === '.jsx' ? 'jsx' : 'js',
    sourcefile: filename,
    target: 'node20',
  });
  module._compile(transformed.code, filename);
}

require.extensions['.js'] = compile;
require.extensions['.jsx'] = compile;

function writeCoverage() {
  const source = fs.readFileSync(sourcePath, 'utf8');
  const lineCount = source.split('\n').length;
  const lines = {};
  for (let line = 1; line <= lineCount; line += 1) {
    lines[line] = globalThis.__oracleLineHits[line] || 0;
  }
  fs.mkdirSync('coverage', { recursive: true });
  fs.writeFileSync(
    'coverage/coverage-final.json',
    JSON.stringify({
      [sourcePath]: {
        path: sourcePath,
        statementMap: {},
        s: {},
        fnMap: {},
        f: {},
        branchMap: {},
        b: {},
        l: lines,
      },
    }),
  );
}

function runBehavior() {
  const NavigationStepper = require(sourcePath).default;
  const markup = renderToStaticMarkup(
    React.createElement(NavigationStepper),
  );

  for (const label of [
    'Vendor Details',
    'Add vendor details',
    'Upload SOW',
    'Upload Invoices',
    'Back to Vendors',
    'Save &amp; Next',
    'New Vendor',
  ]) {
    assert.match(markup, new RegExp(label));
  }
  assert.match(markup, /Vendor Name/);
  assert.match(markup, /Contact Person/);
  assert.match(markup, /Email Address/);
}

try {
  runBehavior();
  if (process.argv.includes('--coverage')) writeCoverage();
  console.log('TAP version 13');
  console.log('ok 1 - vendor stepper renders its initial workflow');
  console.log('1..1');
  console.log('# tests 1');
  console.log('# pass 1');
  console.log('# fail 0');
} catch (error) {
  console.error(error);
  console.log('TAP version 13');
  console.log('not ok 1 - vendor stepper renders its initial workflow');
  console.log('1..1');
  console.log('# tests 1');
  console.log('# pass 0');
  console.log('# fail 1');
  process.exitCode = 1;
}
