# ADR-0001: Python + FastAPI for the MVP backend

**Status:** accepted   **Date:** 2026-09-30

## Context
The earlier plan had a Spring Boot `world-api` plus Python perception workers. For iteration 1 the goal was a working product quickly, built on this machine. The machine's Maven configuration routes every download through an employer's artifact mirror, which a personal project shouldn't depend on. The perception work (specs 007–012) is Python-native (PyTorch, HF Transformers).

## Options
| Option | Pros | Cons |
|---|---|---|
| Spring Boot world-api + Python workers | Java practice, the original plan | Two runtimes from day one, Maven mirror issue, slower first iteration |
| **Python FastAPI for everything** | One runtime, perception can later run in-process, fast iteration | Less Spring practice in this repo |
| Node (Express/Fastify) | Same language as the web app | Still needs Python for perception |

## Decision
Python + FastAPI. Spring Boot practice lives in **gatehouse**, which this app will use for login (spec 013).

## Consequences
- The API contract (`specs/00x`, `web/src/types.ts`) is language-neutral, so `world-api` can be ported to Spring Boot + JGit later as an exercise, with the existing pytest HTTP tests as the acceptance suite.
- Personal-project Maven builds on this machine need a project-local `settings.xml` pointing at Maven Central.

## Revisit when
Two or more services need the world repo, or you want the port-to-Spring exercise.
