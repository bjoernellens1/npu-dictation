#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <drm/amdxdna_accel.h>

int main(int argc, char **argv)
{
    struct amdxdna_drm_hwctx_entry contexts[64] = {0};
    struct amdxdna_drm_get_array request = {
        .param = DRM_AMDXDNA_HW_CONTEXT_ALL,
        .element_size = sizeof(contexts[0]),
        .num_element = sizeof(contexts) / sizeof(contexts[0]),
        .buffer = (uintptr_t)contexts,
    };
    if (argc > 2) {
        fprintf(stderr, "usage: %s [XDNA device]\n", argv[0]);
        return 2;
    }
    const char *device = argc == 2 ? argv[1] : "/dev/accel/accel0";
    int fd = open(device, O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        perror("open XDNA");
        return 1;
    }
    int result = ioctl(fd, DRM_IOCTL_AMDXDNA_GET_ARRAY, &request);
    if (result < 0) {
        perror("query XDNA contexts");
        close(fd);
        return 1;
    }
    close(fd);
    if (request.num_element > sizeof(contexts) / sizeof(contexts[0]) ||
        request.element_size != sizeof(contexts[0])) {
        fprintf(stderr, "unexpected XDNA context array layout\n");
        return 1;
    }
    for (unsigned int index = 0; index < request.num_element; index++) {
        const struct amdxdna_drm_hwctx_entry *context = &contexts[index];
        printf("%lld %u %u %llu %llu %llu\n", (long long)context->pid,
               context->context_id, context->num_col,
               (unsigned long long)context->command_submissions,
               (unsigned long long)context->command_completions,
               (unsigned long long)context->errors);
    }
    return 0;
}
