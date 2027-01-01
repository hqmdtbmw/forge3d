/* FORGE physical capture acquisition (Linux V4L2).
 * Driver timestamps are NOT certified exposure-end timestamps. Preserve the
 * flags and raw bytes for independent hardware calibration and review.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

struct buffer { void *ptr; size_t length; };
static volatile sig_atomic_t interrupted;
static void stop(int sig) { (void)sig; interrupted = 1; }
static int xioctl(int fd, unsigned long op, void *arg) {
    int r;
    do { r=ioctl(fd,op,arg); } while (r<0 && errno==EINTR && !interrupted);
    return r;
}
static int number(const char *s, unsigned long max, unsigned long *out) {
    char *end=NULL;
    if (!s || !*s || *s=='-' || *s=='+') return -1;
    errno=0;
    unsigned long n=strtoul(s,&end,10);
    if (errno || !end || *end || n==0 || n>max) return -1;
    *out=n; return 0;
}
static FILE *create_file(int dir, const char *name) {
    int fd=openat(dir,name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
    if(fd<0) return NULL;
    FILE *f=fdopen(fd,"wb");
    if(!f) close(fd);
    return f;
}
static int finish_file(FILE **p) {
    if(!*p) return 0;
    FILE *f=*p; *p=NULL;
    int err=fflush(f);
    if(!err) err=fsync(fileno(f));
    if(fclose(f)) err=-1;
    return err;
}
int main(int argc,char **argv) {
    unsigned long width,height,fps,frames;
    if(argc!=7 || number(argv[3],16384,&width) || number(argv[4],16384,&height)
       || number(argv[5],1000,&fps) || number(argv[6],1000000,&frames)) {
        fprintf(stderr,"Usage: %s DEVICE NEW_OUTPUT_DIR WIDTH HEIGHT FPS FRAME_COUNT\n",argv[0]);
        return 2;
    }
    int fd=-1,dir=-1,rc=1,streaming=0;
    struct buffer *buffers=NULL; unsigned count=0;
    FILE *raw=NULL,*csv=NULL,*meta=NULL;
    fd=open(argv[1],O_RDWR|O_NONBLOCK|O_CLOEXEC);
    if(fd<0) { perror("open camera"); goto done; }
    struct v4l2_capability cap={0};
    if(xioctl(fd,VIDIOC_QUERYCAP,&cap)<0) { perror("query camera"); goto done; }
    uint32_t caps=(cap.capabilities & V4L2_CAP_DEVICE_CAPS)?cap.device_caps:cap.capabilities;
    if(!(caps & V4L2_CAP_VIDEO_CAPTURE) || !(caps & V4L2_CAP_STREAMING)) {
        fprintf(stderr,"Single-plane streaming video capture required\n"); goto done;
    }
    struct v4l2_format fmt={0};
    fmt.type=V4L2_BUF_TYPE_VIDEO_CAPTURE;
    fmt.fmt.pix.width=(uint32_t)width; fmt.fmt.pix.height=(uint32_t)height;
    fmt.fmt.pix.pixelformat=V4L2_PIX_FMT_MJPEG; fmt.fmt.pix.field=V4L2_FIELD_ANY;
    if(xioctl(fd,VIDIOC_S_FMT,&fmt)<0) { perror("set MJPEG format"); goto done; }
    if(fmt.fmt.pix.width!=width || fmt.fmt.pix.height!=height ||
       fmt.fmt.pix.pixelformat!=V4L2_PIX_FMT_MJPEG) {
        fprintf(stderr,"Camera cannot supply requested exact MJPEG dimensions\n"); goto done;
    }
    struct v4l2_streamparm parm={0};
    parm.type=V4L2_BUF_TYPE_VIDEO_CAPTURE;
    parm.parm.capture.timeperframe.numerator=1;
    parm.parm.capture.timeperframe.denominator=(uint32_t)fps;
    if(xioctl(fd,VIDIOC_S_PARM,&parm)<0) { perror("set frame rate"); goto done; }
    if(!parm.parm.capture.timeperframe.numerator ||
       (uint64_t)parm.parm.capture.timeperframe.numerator*fps!=parm.parm.capture.timeperframe.denominator) {
        fprintf(stderr,"Camera cannot supply requested exact frame rate\n"); goto done;
    }
    struct v4l2_requestbuffers req={0};
    req.count=4; req.type=V4L2_BUF_TYPE_VIDEO_CAPTURE; req.memory=V4L2_MEMORY_MMAP;
    if(xioctl(fd,VIDIOC_REQBUFS,&req)<0 || !req.count || req.count>64) {
        fprintf(stderr,"Cannot allocate capture buffers\n"); goto done;
    }
    count=req.count; buffers=calloc(count,sizeof(*buffers));
    if(!buffers) { perror("calloc"); goto done; }
    for(unsigned i=0;i<count;i++) {
        struct v4l2_buffer b={0}; b.type=req.type; b.memory=req.memory; b.index=i;
        if(xioctl(fd,VIDIOC_QUERYBUF,&b)<0) { perror("query buffer"); goto done; }
        buffers[i].length=b.length;
        buffers[i].ptr=mmap(NULL,b.length,PROT_READ|PROT_WRITE,MAP_SHARED,fd,b.m.offset);
        if(buffers[i].ptr==MAP_FAILED) { buffers[i].ptr=NULL; perror("mmap"); goto done; }
        if(xioctl(fd,VIDIOC_QBUF,&b)<0) { perror("queue buffer"); goto done; }
    }
    if(mkdir(argv[2],0700)<0) { perror("create new capture directory"); goto done; }
    dir=open(argv[2],O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(dir<0) { perror("open capture directory"); goto done; }
    raw=create_file(dir,"camera.mjpg"); csv=create_file(dir,"driver.csv");
    if(!raw || !csv) { perror("create capture files"); goto done; }
    if(fprintf(csv,"frame_index,sequence,driver_timestamp_ns,flags,byte_offset,byte_length\n")<0) goto done;
    signal(SIGINT,stop); signal(SIGTERM,stop);
    enum v4l2_buf_type type=V4L2_BUF_TYPE_VIDEO_CAPTURE;
    if(xioctl(fd,VIDIOC_STREAMON,&type)<0) { perror("stream on"); goto done; }
    streaming=1;
    uint32_t prev_seq=0; uint64_t prev_ts=0,offset=0;
    for(unsigned long i=0;i<frames;i++) {
        if(interrupted) { fprintf(stderr,"Capture interrupted; partial files retained\n"); goto done; }
        struct pollfd p={.fd=fd,.events=POLLIN};
        int pr;
        do { pr=poll(&p,1,5000); } while(pr<0 && errno==EINTR && !interrupted);
        if(pr<=0 || !(p.revents & POLLIN)) {
            fprintf(stderr,"Camera timeout or poll error; partial files retained\n"); goto done;
        }
        struct v4l2_buffer b={0}; b.type=type; b.memory=V4L2_MEMORY_MMAP;
        if(xioctl(fd,VIDIOC_DQBUF,&b)<0) { perror("dequeue"); goto done; }
        if(b.index>=count || !b.bytesused || b.bytesused>buffers[b.index].length ||
           (b.flags & V4L2_BUF_FLAG_ERROR)) {
            fprintf(stderr,"Invalid or corrupt camera buffer\n"); goto done;
        }
        if((b.flags & V4L2_BUF_FLAG_TIMESTAMP_MASK)!=V4L2_BUF_FLAG_TIMESTAMP_MONOTONIC ||
           b.timestamp.tv_sec<0 || b.timestamp.tv_usec<0 || b.timestamp.tv_usec>=1000000) {
            fprintf(stderr,"Monotonic driver timestamp required\n"); goto done;
        }
        uint64_t ts=(uint64_t)b.timestamp.tv_sec*1000000000ULL+(uint64_t)b.timestamp.tv_usec*1000ULL;
        if(!ts || (i && ((uint32_t)(b.sequence-prev_seq)!=1 || ts<=prev_ts))) {
            fprintf(stderr,"Frame sequence or timestamp discontinuity\n"); goto done;
        }
        if(fwrite(buffers[b.index].ptr,1,b.bytesused,raw)!=b.bytesused ||
           fprintf(csv,"%lu,%" PRIu32 ",%" PRIu64 ",%" PRIu32 ",%" PRIu64 ",%" PRIu32 "\n",
                   i,b.sequence,ts,b.flags,offset,b.bytesused)<0) {
            perror("write capture"); goto done;
        }
        offset+=b.bytesused; prev_seq=b.sequence; prev_ts=ts;
        if(xioctl(fd,VIDIOC_QBUF,&b)<0) { perror("requeue"); goto done; }
    }
    if(finish_file(&raw) || finish_file(&csv)) { perror("flush capture"); goto done; }
    meta=create_file(dir,"capture.json");
    if(!meta) { perror("create metadata"); goto done; }
    if(fprintf(meta,"{\n  \"protocol\": \"forge.v4l2-acquisition/1\",\n"
       "  \"width\": %lu, \"height\": %lu, \"fps\": %lu, \"frames\": %lu,\n"
       "  \"format\": \"MJPEG\", \"timestamp_clock\": \"v4l2-driver-monotonic\",\n"
       "  \"timestamp_source\": \"see-per-frame-flags\",\n"
       "  \"physical_verified\": false, \"exposure_end_verified\": false\n}\n",
       width,height,fps,frames)<0 || finish_file(&meta)) {
        perror("write metadata"); goto done;
    }
    rc=0;
done:
    if(streaming) { enum v4l2_buf_type type=V4L2_BUF_TYPE_VIDEO_CAPTURE; xioctl(fd,VIDIOC_STREAMOFF,&type); }
    if(raw) fclose(raw);
    if(csv) fclose(csv);
    if(meta) fclose(meta);
    if(buffers) { for(unsigned i=0;i<count;i++) if(buffers[i].ptr) munmap(buffers[i].ptr,buffers[i].length); free(buffers); }
    if(dir>=0) close(dir);
    if(fd>=0) close(fd);
    return rc;
}
