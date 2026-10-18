# Structure Evaluation Engine — original workspace POC

This file preserves the original workspace README as historical context. It describes the original mixed Node/Python implementation and is not the specification for the new project.

## Original Node interface

The README described a dependency-free Node module for manually supplied trendlines, support/resistance zones, and regression channels. The declared entry point was `src/index.js`; it produced scored structures, groups, combined buckets, and an `intermediateCode` representation.

## Original Python interface

The README also described a Python pipeline and local browser endpoint. Its sample inputs covered support, resistance, trendline, and Fibonacci structures, with `1D`, `1W`, `5W`, and `1M` frames. Output included touch history and strength scores.

## Preservation note

The current workspace's Python files, Node `package.json`, requirements, generated pipeline outputs, and restart-context ZIP are retained beside this document. Some README paths were stale at the time of capture; the prose is retained for context, not as verified documentation.
