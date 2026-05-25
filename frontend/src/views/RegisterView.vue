<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { message } from "ant-design-vue";

import { registerApi } from "../services/api";
import { setToken } from "../services/auth";

const router = useRouter();

const username = ref("");
const password = ref("");
const confirmPassword = ref("");
const loading = ref(false);

async function handleSubmit() {
  if (!username.value.trim() || !password.value.trim()) {
    message.warning("请输入用户名和密码");
    return;
  }

  if (username.value.trim().length < 3) {
    message.warning("用户名至少 3 个字符");
    return;
  }

  if (password.value.length < 6) {
    message.warning("密码至少 6 个字符");
    return;
  }

  if (password.value !== confirmPassword.value) {
    message.warning("两次输入的密码不一致");
    return;
  }

  loading.value = true;
  try {
    const response = await registerApi({
      username: username.value.trim(),
      password: password.value,
    });
    setToken(response.access_token);
    message.success("注册成功");
    router.push("/");
  } catch (error: any) {
    const detail = error.response?.data?.detail || "注册失败，请稍后再试";
    message.error(detail);
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <div class="auth-page">
    <div class="auth-card">
      <div class="auth-card__header">
        <div class="auth-card__badge">Trip Planner</div>
        <h1 class="auth-card__title">创建账号</h1>
        <p class="auth-card__subtitle">注册后即可使用智能旅行规划</p>
      </div>

      <form class="auth-form" @submit.prevent="handleSubmit">
        <label class="auth-field">
          <span>用户名</span>
          <input
            v-model="username"
            type="text"
            placeholder="至少 3 个字符"
            autocomplete="username"
          />
        </label>

        <label class="auth-field">
          <span>密码</span>
          <input
            v-model="password"
            type="password"
            placeholder="至少 6 个字符"
            autocomplete="new-password"
          />
        </label>

        <label class="auth-field">
          <span>确认密码</span>
          <input
            v-model="confirmPassword"
            type="password"
            placeholder="再次输入密码"
            autocomplete="new-password"
          />
        </label>

        <button class="auth-submit" type="submit" :disabled="loading">
          {{ loading ? "注册中..." : "注册" }}
        </button>
      </form>

      <p class="auth-switch">
        已有账号？<router-link to="/login">立即登录</router-link>
      </p>
    </div>
  </div>
</template>

<style scoped>
.auth-page {
  display: grid;
  place-items: center;
  min-height: 100vh;
  padding: 24px;
}

.auth-card {
  width: 100%;
  max-width: 400px;
  padding: 36px 32px;
  border-radius: 24px;
  background: rgba(255, 255, 255, 0.92);
  box-shadow: 0 22px 55px rgba(98, 116, 164, 0.12);
  backdrop-filter: blur(14px);
}

.auth-card__header {
  text-align: center;
  margin-bottom: 28px;
}

.auth-card__badge {
  display: inline-flex;
  padding: 6px 12px;
  border-radius: 999px;
  background: rgba(109, 130, 222, 0.12);
  color: #5c6ac4;
  font-size: 13px;
  font-weight: 600;
}

.auth-card__title {
  margin: 14px 0 6px;
  color: #1f2937;
  font-size: 26px;
}

.auth-card__subtitle {
  margin: 0;
  color: #667085;
  font-size: 14px;
}

.auth-form {
  display: grid;
  gap: 18px;
}

.auth-field {
  display: grid;
  gap: 6px;
}

.auth-field span {
  color: #465467;
  font-size: 14px;
  font-weight: 600;
}

.auth-field input {
  width: 100%;
  padding: 10px 14px;
  border: 1px solid rgba(98, 116, 164, 0.18);
  border-radius: 12px;
  background: #fbfcff;
  color: #334155;
  font: inherit;
  font-size: 14px;
  outline: none;
  transition: border-color 0.2s;
}

.auth-field input:focus {
  border-color: rgba(109, 130, 222, 0.65);
  box-shadow: 0 0 0 3px rgba(109, 130, 222, 0.12);
}

.auth-submit {
  margin-top: 4px;
  padding: 12px;
  border: none;
  border-radius: 14px;
  background: linear-gradient(135deg, #7386e0 0%, #8f71d8 100%);
  color: #ffffff;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
  transition: opacity 0.2s;
}

.auth-submit:disabled {
  opacity: 0.7;
  cursor: wait;
}

.auth-switch {
  margin: 20px 0 0;
  text-align: center;
  color: #667085;
  font-size: 14px;
}

.auth-switch a {
  color: #5b5bd6;
  font-weight: 600;
  text-decoration: none;
}
</style>
