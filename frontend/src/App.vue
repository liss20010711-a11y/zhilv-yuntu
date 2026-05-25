<template>
  <router-view />
</template>

<style>
:global(body) {
  margin: 0;
  min-width: 320px;
  font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
  background:
    radial-gradient(circle at top left, rgba(175, 198, 255, 0.55), transparent 28%),
    radial-gradient(circle at right 18%, rgba(181, 150, 255, 0.3), transparent 20%),
    linear-gradient(180deg, #eef4ff 0%, #edf2f9 100%);
  color: #1f2937;
}

:global(*) {
  box-sizing: border-box;
}
</style>
