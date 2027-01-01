/* A process of the lab. It sleeps and answers every connection with the same
 * text. The supervisor passes its sockets and files as descriptors from 3 on. */
#include <poll.h>
#include <signal.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <unistd.h>

int main(int argc, char **argv) {
    static const char text[] = "ready\n";
    struct pollfd sockets[8];
    int count = 0;
    (void)argc;

    /* The short name in /proc follows the first argument, without path and details. */
    char name[16] = "";
    const char *start = strrchr(argv[0], '/');
    strncpy(name, start ? start + 1 : argv[0], sizeof name - 1);
    name[strcspn(name, ": ")] = '\0';
    prctl(PR_SET_NAME, name);
    signal(SIGPIPE, SIG_IGN);

    for (int fd = 3; fd < 11; fd++) {
        int listening = 0;
        socklen_t size = sizeof listening;
        if (getsockopt(fd, SOL_SOCKET, SO_ACCEPTCONN, &listening, &size) == 0 && listening)
            sockets[count++] = (struct pollfd){.fd = fd, .events = POLLIN};
    }
    for (;;) {
        if (poll(sockets, count, -1) < 1)
            continue;
        for (int i = 0; i < count; i++) {
            int client = sockets[i].revents ? accept(sockets[i].fd, 0, 0) : -1;
            if (client >= 0) {
                send(client, text, sizeof text - 1, MSG_DONTWAIT);
                close(client);
            }
        }
    }
}
