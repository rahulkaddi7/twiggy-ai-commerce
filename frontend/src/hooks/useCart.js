import { useCallback, useEffect, useState } from "react";
import { cartApi } from "../services/api";

export function useCart(token) {
  const [cart, setCart] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const refreshCart = useCallback(async () => {
    if (!token) {
      setCart(null);
      return null;
    }
    setLoading(true);
    setError("");
    try {
      const data = await cartApi.getCart(token);
      setCart(data);
      return data;
    } catch (err) {
      setError(err.message || "Failed to load cart");
      return null;
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    refreshCart();
  }, [refreshCart]);

  const updateQuantity = useCallback(
    async (dishId, quantity) => {
      setError("");
      try {
        const updated = await cartApi.updateItem(token, dishId, quantity);
        setCart(updated);
        return updated;
      } catch (err) {
        setError(err.message || "Could not update quantity");
        throw err;
      }
    },
    [token]
  );

  const removeItem = useCallback(
    async (dishId) => {
      setError("");
      try {
        const updated = await cartApi.removeItem(token, dishId);
        setCart(updated);
        return updated;
      } catch (err) {
        setError(err.message || "Could not remove item");
        throw err;
      }
    },
    [token]
  );

  const clearCart = useCallback(async () => {
    setError("");
    try {
      const cleared = await cartApi.clearCart(token);
      setCart(cleared);
      return cleared;
    } catch (err) {
      setError(err.message || "Could not clear cart");
      throw err;
    }
  }, [token]);

  return {
    cart,
    setCart,
    loading,
    error,
    setError,
    refreshCart,
    updateQuantity,
    removeItem,
    clearCart,
  };
}
