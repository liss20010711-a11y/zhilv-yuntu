import { createRouter, createWebHistory } from "vue-router";
import { isAuthenticated } from "../services/auth";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      name: "main",
      component: () => import("../views/MainLayout.vue"),
      meta: { requiresAuth: true },
    },
    {
      path: "/login",
      name: "login",
      component: () => import("../views/LoginView.vue"),
      meta: { requiresGuest: true },
    },
    {
      path: "/register",
      name: "register",
      component: () => import("../views/RegisterView.vue"),
      meta: { requiresGuest: true },
    },
  ],
});

router.beforeEach((to, _from, next) => {
  const authenticated = isAuthenticated();

  if (to.meta.requiresAuth && !authenticated) {
    next("/login");
  } else if (to.meta.requiresGuest && authenticated) {
    next("/");
  } else {
    next();
  }
});

export default router;
