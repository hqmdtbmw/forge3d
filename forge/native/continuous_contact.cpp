// Conservative continuous proximity for linearly moving triangles. Unknown is
// not a separation certificate. No claim is made for nonlinear trajectories.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <limits>
#include <numeric>
#include <vector>
namespace {
struct V {
  double x,y,z;
  V operator+(V b)const{return {x+b.x,y+b.y,z+b.z};}
  V operator-(V b)const{return {x-b.x,y-b.y,z-b.z};}
  V operator*(double a)const{return {x*a,y*a,z*a};}
  double operator[](int i)const{return i==0?x:(i==1?y:z);}
};
double dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
double n2(V a){return dot(a,a);}
double norm(V a){return std::sqrt(n2(a));}
V read(const double*p){return {p[0],p[1],p[2]};}
double clamp(double x){return std::max(0.,std::min(1.,x));}
double ps(V p,V a,V b){
  V d=b-a;double n=n2(d);
  return n2(p-(a+d*(n>1e-30?clamp(dot(p-a,d)/n):0.)));
}
double ss(V a,V b,V c,V d){
  V u=b-a,v=d-c,w=a-c;
  double aa=n2(u),bb=dot(u,v),cc=n2(v),dd=dot(u,w),ee=dot(v,w);
  if(aa<1e-30)return ps(a,c,d);
  if(cc<1e-30)return ps(c,a,b);
  double den=aa*cc-bb*bb;
  double s=den>1e-14*aa*cc?clamp((bb*ee-cc*dd)/den):0.;
  double t=(bb*s+ee)/cc;
  if(t<0){t=0;s=clamp(-dd/aa);}
  else if(t>1){t=1;s=clamp((bb-dd)/aa);}
  return n2(w+u*s-v*t);
}
using Face=std::array<V,3>;
double pt(V p,const Face&t){
  V a=t[0],u=t[1]-a,v=t[2]-a,n=cross(u,v);double nn=n2(n);
  double best=std::min({ps(p,t[0],t[1]),ps(p,t[1],t[2]),ps(p,t[2],t[0])});
  if(nn<1e-30)return best;
  V q=p-n*(dot(p-a,n)/nn),w=q-a;
  double uu=n2(u),uv=dot(u,v),vv=n2(v);
  double s=(vv*dot(w,u)-uv*dot(w,v))/nn;
  double r=(uu*dot(w,v)-uv*dot(w,u))/nn;
  if(s>=-1e-12&&r>=-1e-12&&s+r<=1.+1e-12)best=std::min(best,n2(p-q));
  return best;
}
bool st(V p,V q,const Face&t){
  V u=t[1]-t[0],v=t[2]-t[0],d=q-p,h=cross(d,v);
  double det=dot(u,h),scale=norm(u)*norm(v)*norm(d);
  if(std::abs(det)<=1e-14*std::max(scale,1e-30))return false;
  double inv=1./det;V s=p-t[0];double x=dot(s,h)*inv;
  if(x< -1e-12||x>1.+1e-12)return false;
  V z=cross(s,u);double y=dot(d,z)*inv;
  if(y< -1e-12||x+y>1.+1e-12)return false;
  double k=dot(v,z)*inv;return k>=-1e-12&&k<=1.+1e-12;
}
double distance(const Face&a,const Face&b){
  double best=std::numeric_limits<double>::infinity();
  for(int i=0;i<3;i++){
    if(st(a[i],a[(i+1)%3],b)||st(b[i],b[(i+1)%3],a))return 0.;
    best=std::min({best,pt(a[i],b),pt(b[i],a)});
    for(int j=0;j<3;j++)best=std::min(best,ss(a[i],a[(i+1)%3],b[j],b[(j+1)%3]));
  }
  return std::sqrt(std::max(0.,best));
}
struct Box {
  V lo{INFINITY,INFINITY,INFINITY},hi{-INFINITY,-INFINITY,-INFINITY};
  void add(V p){lo={std::min(lo.x,p.x),std::min(lo.y,p.y),std::min(lo.z,p.z)};
                hi={std::max(hi.x,p.x),std::max(hi.y,p.y),std::max(hi.z,p.z)};}
  void add(const Box&b){add(b.lo);add(b.hi);}
  bool hit(const Box&b,double e)const{
    for(int k=0;k<3;k++)if(hi[k]+e<b.lo[k]||b.hi[k]+e<lo[k])return false;
    return true;
  }
};
struct Tri {
  Face a,b;Box box;double speed=0;
  Face at(double t)const{Face out;for(int i=0;i<3;i++)out[i]=a[i]+(b[i]-a[i])*t;return out;}
};
std::vector<Tri> tris(const double*a,const double*b,std::size_t n){
  std::vector<Tri> out(n);
  for(std::size_t i=0;i<n;i++)for(int k=0;k<3;k++){
    auto&t=out[i];t.a[k]=read(a+9*i+3*k);t.b[k]=read(b+9*i+3*k);
    t.box.add(t.a[k]);t.box.add(t.b[k]);t.speed=std::max(t.speed,norm(t.b[k]-t.a[k]));
  }
  return out;
}
struct Node {Box box;int l=-1,r=-1;std::size_t begin=0,end=0;};
struct Tree {
  const std::vector<Tri>&t;std::vector<std::size_t> order;std::vector<Node> nodes;
  explicit Tree(const std::vector<Tri>&v):t(v),order(v.size()){
    std::iota(order.begin(),order.end(),0);if(!v.empty())build(0,v.size());
  }
  int build(std::size_t lo,std::size_t hi){
    int me=static_cast<int>(nodes.size());nodes.emplace_back();Box box;
    for(auto i=lo;i<hi;i++)box.add(t[order[i]].box);
    nodes[me].box=box;nodes[me].begin=lo;nodes[me].end=hi;
    if(hi-lo<=8)return me;
    int axis=0;for(int k=1;k<3;k++)if(box.hi[k]-box.lo[k]>box.hi[axis]-box.lo[axis])axis=k;
    auto mid=lo+(hi-lo)/2;
    std::nth_element(order.begin()+lo,order.begin()+mid,order.begin()+hi,
      [&](std::size_t a,std::size_t b){
        double x=t[a].box.lo[axis]+t[a].box.hi[axis],y=t[b].box.lo[axis]+t[b].box.hi[axis];
        return x==y?a<b:x<y;
      });
    int l=build(lo,mid),r=build(mid,hi);nodes[me].l=l;nodes[me].r=r;return me;
  }
};
// 0 separated, 1 within epsilon at a sample, 2 unresolved interval.
int interval(const Tri&a,const Tri&b,double lo,double hi,double eps,int depth,
             double&elo,double&ehi){
  double mid=(lo+hi)*.5,d=distance(a.at(mid),b.at(mid));
  if(d<=eps){elo=ehi=mid;return 1;}
  if(d>(a.speed+b.speed)*(hi-lo)*.5+eps)return 0;
  if(!depth){elo=lo;ehi=hi;return 2;}
  double l0=0,l1=0,r0=0,r1=0;
  int l=interval(a,b,lo,mid,eps,depth-1,l0,l1);
  if(l==1){elo=l0;ehi=l1;return 1;}
  int r=interval(a,b,mid,hi,eps,depth-1,r0,r1);
  if(r==1){elo=r0;ehi=r1;return 1;}
  if(l==2){elo=l0;ehi=l1;return 2;}
  if(r==2){elo=r0;ehi=r1;return 2;}
  return 0;
}
}
extern "C" {
struct ForgeContactEvent {std::size_t a,b;double lo,hi;int kind;};
struct ForgeContactStats {std::size_t candidates,contacts,uncertain,written;};
// Return 0 for successful execution, not for a clean contact result.
int forge_continuous_contact(const double*a0,const double*a1,std::size_t na,
                             const double*b0,const double*b1,std::size_t nb,
                             double eps,int depth,ForgeContactEvent*events,
                             std::size_t cap,ForgeContactStats*stats){
  if(!a0||!a1||!b0||!b1||!stats||!std::isfinite(eps)||eps<=0||
     depth<0||depth>16||(cap&&!events))return 1;
  *stats={0,0,0,0};
  for(std::size_t i=0;i<na*9;i++)if(!std::isfinite(a0[i])||!std::isfinite(a1[i]))return 2;
  for(std::size_t i=0;i<nb*9;i++)if(!std::isfinite(b0[i])||!std::isfinite(b1[i]))return 2;
  auto a=tris(a0,a1,na),b=tris(b0,b1,nb);Tree at(a),bt(b);
  if(!na||!nb)return 0;
  std::vector<std::pair<int,int>> stack{{0,0}};
  while(!stack.empty()){
    auto pair=stack.back();stack.pop_back();
    const Node&x=at.nodes[pair.first],&y=bt.nodes[pair.second];
    if(!x.box.hit(y.box,eps))continue;
    if(x.l<0&&y.l<0){
      for(auto i=x.begin;i<x.end;i++)for(auto j=y.begin;j<y.end;j++){
        auto ai=at.order[i],bi=bt.order[j];if(!a[ai].box.hit(b[bi].box,eps))continue;
        stats->candidates++;double lo=0,hi=0;
        int kind=interval(a[ai],b[bi],0.,1.,eps,depth,lo,hi);
        if(!kind)continue;
        if(kind==1)stats->contacts++;else stats->uncertain++;
        if(stats->written<cap)events[stats->written++]={ai,bi,lo,hi,kind};
      }
    }else if(y.l<0||(x.l>=0&&x.end-x.begin>=y.end-y.begin)){
      stack.emplace_back(x.l,pair.second);stack.emplace_back(x.r,pair.second);
    }else{
      stack.emplace_back(pair.first,y.l);stack.emplace_back(pair.first,y.r);
    }
  }
  return 0;
}
}
