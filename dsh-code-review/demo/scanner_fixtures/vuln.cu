#include <cstdio>
#include <cuda_runtime.h>

__global__ void add_one(float *x, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i <= n) x[i] += 1.0f;                     // bug: off-by-one, out of bounds
}

int main() {
    const int n = 1024;
    float host[1024] = {0};
    float *dev = nullptr;
    cudaMalloc(&dev, n * sizeof(float));          // bug: error ignored
    cudaMemcpy(dev, host, n * sizeof(float), cudaMemcpyHostToDevice);   // bug: error ignored
    add_one<<<(n + 255) / 256, 256>>>(dev, n);    // bug: launch error never checked
    cudaError_t err = cudaMemcpy(host, dev, n * sizeof(float), cudaMemcpyDeviceToHost);
    if (err != cudaSuccess) return 1;
    printf("%f\n", host[0]);
    return 0;                                     // bug: dev never freed
}
