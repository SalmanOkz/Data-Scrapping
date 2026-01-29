from bs4 import BeautifulSoup
import requests


url = 'https://realpython.github.io/fake-jobs/'
request = requests.get(url)

soup = BeautifulSoup(request.content,'html.parser') # urlib
soup

complete_title = soup.find('div', class_ = 'container mb-5') #tag , _class
print(complete_title.text.strip())

job_title = soup.find('h2',class_ = 'title is-5').text.strip()
job_sub_title = soup.find('h3',class_ = 'subtitle is-6 company').text.strip()
location = soup.find('p',class_ = 'location').text.strip()
date = soup.find('p',class_ = 'is-small has-text-grey').text.strip()

print(job_title)
print(job_sub_title)
print(location)
print(date)