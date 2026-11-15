"""Verifica se o TensorFlow enxerga a GPU."""
import tensorflow as tf

print(tf.__version__)
print("Compilado para GPU:", tf.test.is_built_with_cuda())
print("GPU disponível:", tf.config.list_physical_devices("GPU"))
