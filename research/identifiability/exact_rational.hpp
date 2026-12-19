#pragma once
// Copyright (c) Don Michael Feeney Jr. -- MIT License.
#include <cstdint>
#include <numeric>
#include <stdexcept>
#include <string>
namespace ai_iv::identifiability {
class Rational {
    static constexpr std::int64_t limit_=1000000000;
    std::int64_t n_=0,d_=1;
public:
    // Reduced components <=1e9; products <=1e18 and sums <=2e18 fit int64.
    // Invalid/range-exceeding arithmetic throws rather than wrapping.
    Rational(std::int64_t n=0,std::int64_t d=1) {
        if(n<0||d<=0)throw std::domain_error("nonnegative rational required");
        const auto g=std::gcd(n,d);n_=n/g;d_=d/g;
        if(n_>limit_||d_>limit_)throw std::overflow_error("rational domain exceeded");
    }
    std::string str()const{return std::to_string(n_)+(d_==1?"":"/"+std::to_string(d_));}
    friend bool operator==(Rational a,Rational b){return a.n_==b.n_&&a.d_==b.d_;}
    friend bool operator!=(Rational a,Rational b){return !(a==b);}
    friend bool operator<(Rational a,Rational b){return a.n_*b.d_<b.n_*a.d_;}
    friend bool operator>(Rational a,Rational b){return b<a;}
    friend bool operator<=(Rational a,Rational b){return !(b<a);}
    friend bool operator>=(Rational a,Rational b){return !(a<b);}
    friend Rational operator+(Rational a,Rational b){return Rational(a.n_*b.d_+b.n_*a.d_,a.d_*b.d_);}
    friend Rational operator-(Rational a,Rational b){return Rational(a.n_*b.d_-b.n_*a.d_,a.d_*b.d_);}
    friend Rational operator*(Rational a,Rational b){return Rational(a.n_*b.n_,a.d_*b.d_);}
    friend Rational operator/(Rational a,Rational b){
        if(b.n_==0)throw std::domain_error("division by zero");
        return Rational(a.n_*b.d_,a.d_*b.n_);
    }
};
}
