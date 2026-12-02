import tseslint from "typescript-eslint";
export default [
  ...tseslint.configs.recommended,
  { ignores: ["dist/**", "dist-main/**", "node_modules/**", "release/**", "storybook-static/**"] },
];
