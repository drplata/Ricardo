import type { Config } from "jest";

const config: Config = {
  displayName: "strategy-investor-frontend",
  testEnvironment: "jsdom",

  // Setup files run after the test framework is installed
  setupFilesAfterEnv: ["<rootDir>/jest.setup.ts"],

  // Module name mapping (mirrors tsconfig paths)
  moduleNameMapper: {
    "^@/(.*)$": "<rootDir>/src/$1",
    // Stub CSS modules & static assets
    "\\.(css|less|scss|sass)$": "identity-obj-proxy",
    "\\.(jpg|jpeg|png|gif|webp|avif|ico|bmp|svg)$":
      "<rootDir>/__mocks__/fileMock.ts",
    // Mock ESM-only packages (react-markdown + remark-gfm pull 75+ ESM deps)
    "^react-markdown$": "<rootDir>/__mocks__/react-markdown.tsx",
    "^remark-gfm$": "<rootDir>/__mocks__/remark-gfm.ts",
  },

  // TypeScript transform via ts-jest
  transform: {
    "^.+\\.(ts|tsx)$": [
      "ts-jest",
      {
        tsconfig: "tsconfig.jest.json",
      },
    ],
  },

  // Test file patterns
  testMatch: [
    "<rootDir>/src/**/__tests__/**/*.{ts,tsx}",
    "<rootDir>/src/**/*.{spec,test}.{ts,tsx}",
  ],

  // Coverage configuration
  collectCoverageFrom: [
    "src/**/*.{ts,tsx}",
    "!src/**/*.d.ts",
    "!src/**/index.ts",
    "!src/app/layout.tsx",
    "!src/app/globals.css",
  ],

  coverageThreshold: {
    global: {
      branches: 40,
      functions: 50,
      lines: 50,
      statements: 50,
    },
  },

  // Ignore patterns
  testPathIgnorePatterns: ["/node_modules/", "/.next/", "/out_static/"],
  transformIgnorePatterns: [
    "/node_modules/(?!(@phosphor-icons|lucide-react)/)",
  ],
};

export default config;
