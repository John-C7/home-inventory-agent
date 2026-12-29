/** The screens, in React Native's own test environment. The parts without screens are tested by vitest (test/). */
module.exports = {
  preset: "jest-expo/android",
  testMatch: ["<rootDir>/screens/**/*.test.tsx"],
  testTimeout: 60_000,
};
